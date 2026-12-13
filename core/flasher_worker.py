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
    img_path = job["image_path"]
    verify_safe_target(dev_path, job.get("allow_usb_hdd", False))
    unmount_all(dev_path)

    if job.get("bad_blocks"):
        do_badblocks(dev_path, int(job.get("bad_blocks_passes", 1)))

    emit("PROGRESS", 6.0, "Clearing MBR/PBR/GPT structures...")
    run_cmd(["wipefs", "-a", dev_path], check=False)

    p = Path(img_path)
    ext = p.suffix.lower()
    total = p.stat().st_size
    emit("LOG", f"Writing in DD Image mode: {img_path} -> {dev_path}")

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
    with src_ctx as src, open(dev_path, "wb", buffering=0) as dst:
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
    run_cmd(["sync"], check=False)
    run_cmd(["partprobe", dev_path], check=False)
    emit("PROGRESS", 100.0, "READY")
    emit("DONE", "DD image written successfully.")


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


def do_format_or_iso(job: dict) -> None:
    dev_path = job["device"]
    mode = job["mode"]  # "format_only" or "iso_mode"
    part_scheme = job.get("partition_scheme", "GPT").upper()
    fs = job.get("file_system", "FAT32")
    label = job.get("volume_label", "RUFUS_USB")
    quick = bool(job.get("quick_format", True))
    cluster_bytes = int(job.get("cluster_bytes", 0))
    extended_label = bool(job.get("extended_label", True))
    persistence_mb = int(job.get("persistence_mb", 0))
    img_path = job.get("image_path") or ""
    autounattend_xml = job.get("autounattend_xml") or ""

    dev_info = verify_safe_target(dev_path, job.get("allow_usb_hdd", False))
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

    if persistence_mb > 0 and total_mb > (persistence_mb + 256):
        split_end = f"{total_mb - persistence_mb}MiB"
        run_cmd(["parted", "-s", "-a", "optimal", dev_path, "mkpart", "primary", parted_fs, "1MiB", split_end])
        run_cmd(["parted", "-s", "-a", "optimal", dev_path, "mkpart", "primary", "ext4", split_end, "100%"])
    else:
        run_cmd(["parted", "-s", "-a", "optimal", dev_path, "mkpart", "primary", parted_fs, "1MiB", "100%"])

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

    if persistence_mb > 0 and total_mb > (persistence_mb + 256):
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
                proc = subprocess.Popen(
                    ["7z", "x", "-y", "-bsp1", f"-o{mnt_dir}", img_path],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                )
                pct_re = re.compile(r"(\d+)%")
                assert proc.stdout is not None
                for raw in proc.stdout:
                    line = raw.strip()
                    if not line:
                        continue
                    m = pct_re.search(line)
                    if m:
                        p7z = int(m.group(1))
                        overall = 40.0 + (p7z * 0.54)
                        emit("PROGRESS", round(overall, 1), f"Copying ISO files: {p7z}%")
                    elif line.startswith("- ") or "Extracting" in line:
                        emit("LOG", line[:120])
                rc = proc.wait()
                if rc != 0:
                    raise RuntimeError(f"ISO extraction failed (7z exit code {rc})")

            if autounattend_xml:
                emit("PROGRESS", 95.0, "Applying Windows customization (autounattend.xml)...")
                out_xml = Path(mnt_dir) / "autounattend.xml"
                out_xml.write_text(autounattend_xml, encoding="utf-8")
                emit("LOG", f"Wrote {out_xml}")

            if extended_label:
                autorun = Path(mnt_dir) / "autorun.inf"
                if not autorun.exists():
                    autorun.write_text(
                        f"[AutoRun]\r\nLabel={label.strip() or 'Rufus USB'}\r\n",
                        encoding="utf-8",
                    )
                    emit("LOG", f"Created {autorun}")

            emit("PROGRESS", 97.0, "Finalizing, please wait...")
            run_cmd(["sync"], check=False)
            run_cmd(["umount", mnt_dir])
    finally:
        shutil.rmtree(mnt_dir, ignore_errors=True)

    run_cmd(["sync"], check=False)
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
