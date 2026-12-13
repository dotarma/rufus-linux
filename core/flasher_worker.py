#!/usr/bin/env python3
"""Privileged Linux USB flashing/formatting worker (invoked via pkexec).

Emits structured line protocol on stdout for the PySide6 GUI:
  LOG|<message>
  PROGRESS|<float 0..100>|<status_text>
  ERROR|<message>
  DONE|<message>
"""

from __future__ import annotations

import argparse
import bz2
import gzip
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PROTECTED_MOUNTS = {"/", "/home", "/boot", "/boot/efi", "/var", "/usr", "/etc", "[SWAP]"}


def emit(kind: str, *parts: object) -> None:
    line = "|".join([kind] + [str(p).replace("\n", " ") for p in parts])
    print(line, flush=True)


def run_cmd(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    emit("LOG", f"$ {' '.join(cmd)}")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.stdout.strip():
        for ln in proc.stdout.strip().splitlines()[:20]:
            emit("LOG", f"  {ln}")
    if proc.stderr.strip():
        for ln in proc.stderr.strip().splitlines()[:20]:
            emit("LOG", f"  [stderr] {ln}")
    if check and proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr.strip()}")
    return proc


def verify_safe_target(dev_path: str, allow_usb_hdd: bool) -> dict:
    """Strictly verify target is a safe removable/USB block device, never an OS disk."""
    if not re.match(r"^/dev/(sd[a-z]+|mmcblk[0-9]+)$", dev_path):
        raise RuntimeError(f"Refusing unsafe target path: {dev_path}")

    res = subprocess.run(
        ["lsblk", "-J", "-b", "-p", "-o", "NAME,SIZE,TRAN,RM,HOTPLUG,TYPE,MOUNTPOINTS,FSTYPE", dev_path],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(res.stdout)
    devs = data.get("blockdevices") or []
    if not devs:
        raise RuntimeError(f"Device not found: {dev_path}")
    dev = devs[0]
    if (dev.get("type") or "").lower() != "disk":
        raise RuntimeError(f"Target is not a whole disk: {dev_path}")

    def _walk(node: dict) -> None:
        for mp in node.get("mountpoints") or []:
            if mp in PROTECTED_MOUNTS:
                raise RuntimeError(f"SAFETY BLOCK: {dev_path} contains protected mount {mp}")
        for ch in node.get("children") or []:
            ct = (ch.get("type") or "").lower()
            fs = (ch.get("fstype") or "").lower()
            if ct in {"lvm", "crypt", "dm"} or "lvm" in fs:
                raise RuntimeError(f"SAFETY BLOCK: {dev_path} contains LVM/encrypted volume")
            _walk(ch)

    _walk(dev)

    tran = (dev.get("tran") or "").lower()
    rm = bool(dev.get("rm"))
    if not (rm or (allow_usb_hdd and tran == "usb")):
        raise RuntimeError(f"SAFETY BLOCK: {dev_path} is neither removable nor an allowed USB drive (tran={tran}, rm={rm})")

    return dev


def verify_safe_partition(part_path: str, allow_usb_hdd: bool) -> dict:
    """Strictly verify target is a partition belonging to a safe removable/USB disk."""
    if not re.match(r"^/dev/(sd[a-z]+[0-9]+|mmcblk[0-9]+p[0-9]+)$", part_path):
        raise RuntimeError(f"Refusing unsafe partition path: {part_path}")

    res = subprocess.run(
        ["lsblk", "-J", "-b", "-p", "-o", "NAME,PKNAME,SIZE,TYPE,MOUNTPOINTS,FSTYPE", part_path],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(res.stdout)
    devs = data.get("blockdevices") or []
    if not devs:
        raise RuntimeError(f"Partition not found: {part_path}")
    part = devs[0]
    if (part.get("type") or "").lower() != "part":
        raise RuntimeError(f"Target is not a partition: {part_path}")

    for mp in part.get("mountpoints") or []:
        if mp in PROTECTED_MOUNTS:
            raise RuntimeError(f"SAFETY BLOCK: {part_path} is mounted on protected path {mp}")

    pkname = (part.get("pkname") or "").strip()
    if not pkname:
        raise RuntimeError(f"Could not resolve parent disk for {part_path}")
    parent_disk = pkname if pkname.startswith("/dev/") else f"/dev/{pkname}"
    verify_safe_target(parent_disk, allow_usb_hdd)
    part["parent_disk"] = parent_disk
    return part


def unmount_all(dev_path: str) -> None:
    emit("PROGRESS", 5.0, "Closing existing volume...")
    res = subprocess.run(
        ["lsblk", "-ln", "-o", "PATH,MOUNTPOINT", dev_path],
        capture_output=True,
        text=True,
    )
    for line in res.stdout.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2 and parts[1].strip():
            mp = parts[1].strip()
            emit("LOG", f"Unmounting {parts[0]} from {mp}")
            subprocess.run(["umount", "-f", parts[0]], capture_output=True, text=True)


def partition_node(dev_path: str, index: int) -> str:
    if "mmcblk" in dev_path:
        return f"{dev_path}p{index}"
    return f"{dev_path}{index}"


def do_save_image(job: dict) -> None:
    dev_path = job["device"]
    out_path = job["output_path"]
    dev_info = verify_safe_target(dev_path, job.get("allow_usb_hdd", False))
    total = int(dev_info.get("size") or 0)
    emit("LOG", f"Saving disk image of {dev_path} ({total} bytes) to {out_path}")

    chunk = 4 * 1024 * 1024
    done = 0
    t0 = time.monotonic()
    with open(dev_path, "rb") as src, open(out_path, "wb") as dst:
        while True:
            buf = src.read(chunk)
            if not buf:
                break
            dst.write(buf)
            done += len(buf)
            pct = min(99.5, (done * 100.0 / total)) if total > 0 else 0.0
            elapsed = max(0.1, time.monotonic() - t0)
            mb_s = done / (1024 * 1024) / elapsed
            emit("PROGRESS", round(pct, 2), f"Saving image: {pct:.1f}% ({mb_s:.1f} MB/s)")
        dst.flush()
        os.fsync(dst.fileno())
    # Fix ownership back to invoking user if uid/gid supplied
    uid = job.get("owner_uid")
    gid = job.get("owner_gid")
    if uid is not None and gid is not None:
        try:
            os.chown(out_path, int(uid), int(gid))
        except Exception:
            pass
    emit("PROGRESS", 100.0, "READY")
    emit("DONE", f"Saved disk image to {out_path}")


def do_badblocks(dev_path: str, passes: int) -> None:
    emit("LOG", f"Running bad blocks check on {dev_path} ({passes} pass(es))...")
    patterns = ["0x55", "0xaa", "0xff", "0x00"][: max(1, min(4, passes))]
    for idx, pat in enumerate(patterns, 1):
        emit("PROGRESS", 2.0 + (idx - 1) * 3.0, f"Bad Blocks: Write pass {idx}/{len(patterns)} (pattern {pat})")
        run_cmd(["badblocks", "-w", "-t", pat, "-b", "4096", "-c", "1024", dev_path])


def do_dd_write(job: dict) -> None:
    dev_path = job["device"]
    target_part = (job.get("target_partition") or "").strip()
    img_path = job["image_path"]
    allow_hdd = bool(job.get("allow_usb_hdd", False))

    if target_part:
        target_info = verify_safe_partition(target_part, allow_hdd)
        write_dev = target_part
        emit("LOG", f"[EXPERIMENTAL] DD write targeted to partition {target_part} (preserving partition table)")
    else:
        target_info = verify_safe_target(dev_path, allow_hdd)
        write_dev = dev_path

    unmount_all(write_dev)

    if job.get("bad_blocks"):
        do_badblocks(write_dev, int(job.get("bad_blocks_passes", 1)))

    emit("PROGRESS", 6.0, "Clearing signatures..." if target_part else "Clearing MBR/PBR/GPT structures...")
    run_cmd(["wipefs", "-a", write_dev], check=False)

    p = Path(img_path)
    ext = p.suffix.lower()
    total = p.stat().st_size
    target_bytes = int(target_info.get("size") or 0)
    if ext not in {".gz", ".bz2", ".xz", ".lzma"} and target_bytes > 0 and total > target_bytes:
        raise RuntimeError(f"Image ({total} bytes) is larger than target {write_dev} ({target_bytes} bytes)")

    emit("LOG", f"Writing in DD Image mode: {img_path} -> {write_dev}")

    if ext == ".gz":
        src_ctx = gzip.open(p, "rb")
        compressed = True
    elif ext == ".bz2":
        src_ctx = bz2.open(p, "rb")
        compressed = True
    elif ext in {".xz", ".lzma"}:
        src_ctx = lzma.open(p, "rb")
        compressed = True
    else:
        src_ctx = open(p, "rb")
        compressed = False

    chunk = 4 * 1024 * 1024
    done = 0
    t0 = time.monotonic()
    with src_ctx as src, open(write_dev, "wb", buffering=0) as dst:
        while True:
            buf = src.read(chunk)
            if not buf:
                break
            dst.write(buf)
            done += len(buf)
            if not compressed and total > 0:
                pct = min(98.0, 8.0 + (done * 90.0 / total))
            else:
                pct = min(95.0, 10.0 + (done / (1024 * 1024)) % 85.0)
            elapsed = max(0.1, time.monotonic() - t0)
            mb_s = done / (1024 * 1024) / elapsed
            emit("PROGRESS", round(pct, 2), f"Writing image: {pct:.1f}% ({mb_s:.1f} MB/s)")
        os.fsync(dst.fileno())

    emit("PROGRESS", 99.0, "Finalizing, please wait...")
    _sync_with_progress()
    if not target_part:
        run_cmd(["partprobe", dev_path], check=False)
    emit("PROGRESS", 100.0, "READY")
    emit("DONE", f"DD image written successfully to {write_dev}.")


def _mkfs_partition(part: str, fs: str, label: str, quick: bool, cluster_bytes: int) -> None:
    fs_u = fs.upper()
    clean_label = label.strip() or "NO_LABEL"

    if "FAT32" in fs_u:
        lbl = clean_label[:11].upper()
        cmd = ["mkfs.vfat", "-F", "32", "-n", lbl]
        if cluster_bytes >= 512:
            spc = max(1, min(128, cluster_bytes // 512))
            cmd.extend(["-s", str(spc)])
        cmd.append(part)
        run_cmd(cmd)
    elif fs_u == "NTFS":
        lbl = clean_label[:32]
        cmd = ["mkfs.ntfs", "-L", lbl]
        if quick:
            cmd.append("-f")
        if cluster_bytes >= 512:
            cmd.extend(["-c", str(cluster_bytes)])
        cmd.append(part)
        run_cmd(cmd)
    elif fs_u == "EXFAT":
        lbl = clean_label[:15]
        cmd = ["mkfs.exfat", "-L", lbl]
        if cluster_bytes >= 512:
            cmd.extend(["-c", str(cluster_bytes)])
        cmd.append(part)
        run_cmd(cmd)
    elif fs_u == "UDF":
        lbl = clean_label[:30]
        run_cmd(["mkfs.udf", "-l", lbl, part])
    elif fs_u == "EXT4":
        lbl = clean_label[:16]
        run_cmd(["mkfs.ext4", "-F", "-L", lbl, part])
    else:
        raise RuntimeError(f"Unsupported filesystem: {fs}")


def _extract_iso_loop_copy(img_path: str, mnt_dir: str) -> bool:
    """Mount ISO via loop device and copy files with real-time byte-level progress."""
    iso_mnt = tempfile.mkdtemp(prefix="rufus_linux_iso_")
    mounted = False
    try:
        res = subprocess.run(
            ["mount", "-o", "loop,ro", img_path, iso_mnt],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            emit("LOG", f"Loop mount unavailable ({res.stderr.strip()}), falling back to 7z...")
            return False
        mounted = True
        emit("LOG", f"Mounted ISO read-only at {iso_mnt}; scanning files...")

        dirs: list[str] = []
        files: list[tuple[str, str, int]] = []
        total_bytes = 0
        for root, dnames, fnames in os.walk(iso_mnt):
            rel_root = os.path.relpath(root, iso_mnt)
            if rel_root != ".":
                dirs.append(rel_root)
            for fn in fnames:
                src_p = os.path.join(root, fn)
                rel_p = fn if rel_root == "." else os.path.join(rel_root, fn)
                dst_p = os.path.join(mnt_dir, rel_p)
                try:
                    sz = os.path.getsize(src_p)
                except OSError:
                    sz = 0
                files.append((src_p, dst_p, sz))
                total_bytes += sz

        for d in dirs:
            os.makedirs(os.path.join(mnt_dir, d), exist_ok=True)

        emit("LOG", f"Copying {len(files)} files ({total_bytes / (1024 * 1024):.1f} MiB)...")
        copied = 0
        t0 = time.monotonic()
        last_emit = 0.0
        chunk = 2 * 1024 * 1024

        for src_p, dst_p, _sz in files:
            os.makedirs(os.path.dirname(dst_p), exist_ok=True)
            rel_name = os.path.relpath(src_p, iso_mnt)
            with open(src_p, "rb") as fsrc, open(dst_p, "wb") as fdst:
                while True:
                    buf = fsrc.read(chunk)
                    if not buf:
                        break
                    fdst.write(buf)
                    copied += len(buf)
                    now = time.monotonic()
                    if now - last_emit >= 0.15:
                        iso_pct = min(100.0, (copied * 100.0 / total_bytes)) if total_bytes > 0 else 100.0
                        overall = 40.0 + (iso_pct * 0.54)
                        mb_s = copied / (1024 * 1024) / max(0.1, now - t0)
                        emit("PROGRESS", round(overall, 1), f"Copying ISO files: {iso_pct:.1f}% ({mb_s:.1f} MB/s)")
                        last_emit = now
            emit("LOG", f"  Copied {rel_name}")

        emit("PROGRESS", 94.0, "Copying ISO files: 100.0%")
        return True
    finally:
        if mounted:
            subprocess.run(["umount", iso_mnt], capture_output=True, text=True)
        shutil.rmtree(iso_mnt, ignore_errors=True)


def _extract_iso_7z_fallback(img_path: str, mnt_dir: str) -> None:
    """Fallback 7z extractor with real-time statvfs byte progress (fixes \\r pipe buffering)."""
    import threading

    total_bytes = max(1, os.path.getsize(img_path))
    st0 = os.statvfs(mnt_dir)
    base_used = (st0.f_blocks - st0.f_bfree) * st0.f_frsize
    stop_evt = threading.Event()
    t0 = time.monotonic()

    def _poll_usage() -> None:
        while not stop_evt.is_set():
            try:
                st = os.statvfs(mnt_dir)
                written = max(0, (st.f_blocks - st.f_bfree) * st.f_frsize - base_used)
                iso_pct = min(99.5, written * 100.0 / total_bytes)
                overall = 40.0 + (iso_pct * 0.54)
                mb_s = written / (1024 * 1024) / max(0.1, time.monotonic() - t0)
                emit("PROGRESS", round(overall, 1), f"Copying ISO files: {iso_pct:.1f}% ({mb_s:.1f} MB/s)")
            except Exception:
                pass
            stop_evt.wait(0.35)

    poller = threading.Thread(target=_poll_usage, daemon=True)
    poller.start()
    try:
        proc = subprocess.Popen(
            ["7z", "x", "-y", f"-o{mnt_dir}", img_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        assert proc.stdout is not None
        for raw in iter(lambda: proc.stdout.read(4096), b""):
            txt = raw.decode("utf-8", errors="replace")
            for seg in re.split(r"[\r\n]+", txt):
                seg = seg.strip()
                if seg.startswith("- ") or "Extracting" in seg:
                    emit("LOG", seg[:120])
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ISO extraction failed (7z exit code {rc})")
    finally:
        stop_evt.set()
        poller.join(timeout=1.0)
    emit("PROGRESS", 94.0, "Copying ISO files: 100.0%")


def _sync_with_progress() -> None:
    """Run sync while reporting remaining kernel Dirty+Writeback cache in MB."""
    import threading

    proc = subprocess.Popen(["sync"])
    stop_evt = threading.Event()

    def _read_dirty_kb() -> int:
        total = 0
        try:
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith(("Dirty:", "Writeback:")):
                        parts = line.split()
                        if len(parts) >= 2:
                            total += int(parts[1])
        except Exception:
            pass
        return total

    def _poll() -> None:
        while not stop_evt.is_set() and proc.poll() is None:
            dkb = _read_dirty_kb()
            if dkb >= 1024:
                emit("PROGRESS", 97.5, f"Flushing buffers ({dkb / 1024:.0f} MB left)...")
            else:
                emit("PROGRESS", 98.5, "Finalizing, please wait...")
            stop_evt.wait(0.5)

    t = threading.Thread(target=_poll, daemon=True)
    t.start()
    proc.wait()
    stop_evt.set()
    t.join(timeout=1.0)


def do_format_or_iso(job: dict) -> None:
    dev_path = job["device"]
    target_part = (job.get("target_partition") or "").strip()
    mode = job["mode"]  # "format_only" or "iso_mode"
    part_scheme = job.get("partition_scheme", "GPT").upper()
    fs = job.get("file_system", "FAT32")
    label = job.get("volume_label", "RUFUS_USB")
    quick = bool(job.get("quick_format", True))
    cluster_bytes = int(job.get("cluster_bytes", 0))
    extended_label = bool(job.get("extended_label", True))
    persistence_mb = int(job.get("persistence_mb", 0))
    leave_free_space_mb = max(0, int(job.get("leave_free_space_mb", 0)))
    img_path = job.get("image_path") or ""
    autounattend_xml = job.get("autounattend_xml") or ""
    allow_hdd = bool(job.get("allow_usb_hdd", False))

    if target_part:
        # EXPERIMENTAL: Flash directly into an existing USB partition without touching partition table
        verify_safe_partition(target_part, allow_hdd)
        emit("LOG", f"[EXPERIMENTAL] Flashing directly into partition {target_part} (preserving partition table & other partitions)")
        unmount_all(target_part)

        if job.get("bad_blocks"):
            do_badblocks(target_part, int(job.get("bad_blocks_passes", 1)))

        emit("PROGRESS", 18.0, f"Clearing partition signatures ({target_part})...")
        run_cmd(["wipefs", "-a", target_part], check=False)

        p1 = target_part
        emit("PROGRESS", 28.0, f"Formatting {p1} ({fs})...")
        _mkfs_partition(p1, fs, label, quick, cluster_bytes)
    else:
        dev_info = verify_safe_target(dev_path, allow_hdd)
        total_mb = int(dev_info.get("size") or 0) // (1024 * 1024)
        unmount_all(dev_path)

        if job.get("bad_blocks"):
            do_badblocks(dev_path, int(job.get("bad_blocks_passes", 1)))

        emit("PROGRESS", 10.0, "Clearing MBR/PBR/GPT structures...")
        run_cmd(["wipefs", "-a", dev_path], check=False)
        # Zero first 2 MiB to ensure clean table
        with open(dev_path, "r+b", buffering=0) as f:
            f.write(b"\x00" * (2 * 1024 * 1024))
            os.fsync(f.fileno())

        emit("PROGRESS", 18.0, f"Partitioning ({part_scheme})...")
        ptable = "gpt" if part_scheme == "GPT" else "msdos"
        run_cmd(["parted", "-s", dev_path, "mklabel", ptable])

        parted_fs = "fat32"
        if fs.upper() == "NTFS":
            parted_fs = "ntfs"
        elif fs.upper() == "EXT4":
            parted_fs = "ext4"

        usable_mb = total_mb
        if leave_free_space_mb > 0 and total_mb > (leave_free_space_mb + 256):
            usable_mb = total_mb - leave_free_space_mb
            emit(
                "LOG",
                f"[EXPERIMENTAL] Leaving ~{leave_free_space_mb} MiB unallocated free space at end of {dev_path} (usable: {usable_mb} MiB / {total_mb} MiB)",
            )
            end_spec = f"{usable_mb}MiB"
        else:
            end_spec = "100%"

        if persistence_mb > 0 and usable_mb > (persistence_mb + 256):
            split_end = f"{usable_mb - persistence_mb}MiB"
            run_cmd(["parted", "-s", "-a", "optimal", dev_path, "mkpart", "primary", parted_fs, "1MiB", split_end])
            run_cmd(["parted", "-s", "-a", "optimal", dev_path, "mkpart", "primary", "ext4", split_end, end_spec])
        else:
            run_cmd(["parted", "-s", "-a", "optimal", dev_path, "mkpart", "primary", parted_fs, "1MiB", end_spec])

        if part_scheme == "GPT":
            run_cmd(["parted", "-s", dev_path, "set", "1", "msftdata", "on"], check=False)
        else:
            run_cmd(["parted", "-s", dev_path, "set", "1", "boot", "on"], check=False)

        run_cmd(["partprobe", dev_path], check=False)
        run_cmd(["udevadm", "settle"], check=False)
        time.sleep(1.0)

        p1 = partition_node(dev_path, 1)
        if not os.path.exists(p1):
            time.sleep(1.5)
        if not os.path.exists(p1):
            raise RuntimeError(f"Partition node did not appear: {p1}")

        emit("PROGRESS", 28.0, f"Formatting ({fs})...")
        _mkfs_partition(p1, fs, label, quick, cluster_bytes)

        if persistence_mb > 0 and usable_mb > (persistence_mb + 256):
            p2 = partition_node(dev_path, 2)
            if os.path.exists(p2):
                emit("PROGRESS", 35.0, "Formatting persistent partition (ext4 / casper-rw)...")
                run_cmd(["mkfs.ext4", "-F", "-L", "casper-rw", p2])

    mnt_dir = tempfile.mkdtemp(prefix="rufus_linux_mnt_")
    try:
        if mode == "iso_mode" or extended_label or autounattend_xml:
            emit("PROGRESS", 40.0, "Mounting target volume...")
            run_cmd(["mount", p1, mnt_dir])

            if mode == "iso_mode" and img_path:
                emit("LOG", f"Extracting ISO files from {img_path} to {mnt_dir}")
                if not _extract_iso_loop_copy(img_path, mnt_dir):
                    _extract_iso_7z_fallback(img_path, mnt_dir)

            if autounattend_xml:
                emit("PROGRESS", 95.0, "Applying Windows customization (autounattend.xml)...")
                out_xml = Path(mnt_dir) / "autounattend.xml"
                out_xml.write_text(autounattend_xml, encoding="utf-8")
                emit("LOG", f"Wrote {out_xml}")

            if extended_label:
                existing = {p.name.lower() for p in Path(mnt_dir).iterdir()}
                if "autorun.inf" not in existing:
                    autorun = Path(mnt_dir) / "autorun.inf"
                    autorun.write_text(
                        f"[AutoRun]\r\nLabel={label.strip() or 'Rufus USB'}\r\n",
                        encoding="utf-8",
                    )
                    emit("LOG", f"Created {autorun}")

            emit("PROGRESS", 97.0, "Finalizing, please wait...")
            _sync_with_progress()
            run_cmd(["umount", mnt_dir])
    finally:
        shutil.rmtree(mnt_dir, ignore_errors=True)

    _sync_with_progress()
    emit("PROGRESS", 100.0, "READY")
    emit("DONE", "Operation completed successfully.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Rufus Linux privileged flasher worker")
    parser.add_argument("--job", required=True, help="Path to JSON job file")
    args = parser.parse_args()

    try:
        job = json.loads(Path(args.job).read_text(encoding="utf-8"))
        mode = job.get("mode")
        if mode == "save_image":
            do_save_image(job)
        elif mode == "dd_mode":
            do_dd_write(job)
        elif mode in {"format_only", "iso_mode"}:
            do_format_or_iso(job)
        else:
            raise RuntimeError(f"Unknown mode: {mode}")
        return 0
    except Exception as exc:
        emit("ERROR", str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
