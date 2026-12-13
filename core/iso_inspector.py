"""ISO / Disk Image inspector and streaming checksum calculator (Rufus 4.16 parity)."""

from __future__ import annotations

import hashlib
import os
import struct
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional


COMPRESSED_EXTS = {".gz", ".bz2", ".xz", ".zst", ".lzma", ".zip", ".7z"}
RAW_IMAGE_EXTS = {".img", ".raw", ".dd", ".vhd", ".vhdx", ".bin"}


@dataclass
class ImageInfo:
    path: str
    filename: str
    size_bytes: int
    is_iso: bool = False
    is_dd_only: bool = False
    is_isohybrid: bool = False
    is_compressed: bool = False
    is_windows: bool = False
    is_efi_bootable: bool = False
    is_bios_bootable: bool = False
    has_persistence_support: bool = False
    has_4gb_file: bool = False
    largest_file_bytes: int = 0
    largest_file_name: str = ""
    volume_label: str = ""
    declared_iso_bytes: int = 0
    is_truncated: bool = False
    missing_bytes: int = 0
    boot_type_summary: str = "Disk or ISO image"
    detected_distro: str = ""
    has_syslinux: bool = False
    has_grub: bool = False
    windows_wim_path: str = ""
    notes: List[str] = field(default_factory=list)


def _read_iso9660_pvd(path: Path) -> tuple[bool, str, int]:
    """Read ISO9660 Primary Volume Descriptor at sector 16 (offset 32768)."""
    try:
        with path.open("rb") as f:
            f.seek(32768)
            pvd = f.read(2048)
            if len(pvd) >= 2048 and pvd[0] == 1 and pvd[1:6] == b"CD001":
                vol_id = pvd[40:72].decode("ascii", errors="ignore").strip()
                vol_space_blocks, = struct.unpack_from("<I", pvd, 80)
                block_size, = struct.unpack_from("<H", pvd, 128)
                if block_size == 0:
                    block_size = 2048
                return True, vol_id, vol_space_blocks * block_size
    except Exception:
        pass
    return False, "", 0


def _check_isohybrid(path: Path) -> tuple[bool, bool]:
    """Check MBR (0x55AA at 510) and GPT ('EFI PART' at 512) signatures."""
    has_mbr = False
    has_gpt = False
    try:
        with path.open("rb") as f:
            head = f.read(1024)
            if len(head) >= 512 and head[510:512] == b"\x55\xaa":
                # Verify there is at least one non-zero partition entry or boot code
                has_part = any(head[446:510])
                has_code = any(head[0:440])
                has_mbr = has_part or has_code
            if len(head) >= 520 and head[512:520] == b"EFI PART":
                has_gpt = True
    except Exception:
        pass
    return has_mbr, has_gpt


def _list_iso_entries_7z(path: Path) -> List[tuple[str, int]]:
    """Use 7z -slt to list entries and exact file sizes inside an ISO."""
    entries: List[tuple[str, int]] = []
    try:
        res = subprocess.run(
            ["7z", "l", "-slt", str(path)],
            capture_output=True,
            text=True,
            timeout=20,
        )
        if res.returncode != 0:
            return entries
        cur_path = ""
        cur_size = 0
        in_files = False
        for line in res.stdout.splitlines():
            if line.startswith("----------"):
                in_files = True
                continue
            if not in_files:
                continue
            if line.startswith("Path = "):
                if cur_path:
                    entries.append((cur_path, cur_size))
                cur_path = line[7:].strip().replace("\\", "/")
                cur_size = 0
            elif line.startswith("Size = "):
                try:
                    cur_size = int(line[7:].strip())
                except ValueError:
                    cur_size = 0
        if cur_path:
            entries.append((cur_path, cur_size))
    except Exception:
        pass
    return entries


def inspect_image(image_path: str) -> ImageInfo:
    """Inspect an ISO/disk image file and detect all Rufus-relevant capabilities."""
    p = Path(image_path)
    size_bytes = p.stat().st_size if p.exists() else 0
    ext = p.suffix.lower()

    info = ImageInfo(
        path=str(p),
        filename=p.name,
        size_bytes=size_bytes,
    )

    if ext in COMPRESSED_EXTS:
        info.is_compressed = True
        info.is_dd_only = True
        info.volume_label = p.stem[:32].upper()
        info.boot_type_summary = "Compressed disk image (DD mode)"
        info.notes.append("Compressed image detected; will be streamed directly in DD mode.")
        return info

    is_iso9660, vol_label, declared_bytes = _read_iso9660_pvd(p)
    has_mbr, has_gpt = _check_isohybrid(p)

    if is_iso9660:
        info.is_iso = True
        info.volume_label = vol_label or p.stem[:32].upper()
        info.declared_iso_bytes = declared_bytes
        if declared_bytes > size_bytes and (declared_bytes - size_bytes) > 65536:
            info.is_truncated = True
            info.missing_bytes = declared_bytes - size_bytes
        if has_mbr or has_gpt:
            info.is_isohybrid = True
            info.is_bios_bootable = has_mbr

        entries = _list_iso_entries_7z(p)
        lower_paths = {e[0].lower(): e[1] for e in entries}

        for ep, esz in entries:
            if esz > info.largest_file_bytes:
                info.largest_file_bytes = esz
                info.largest_file_name = ep
            if esz >= 4 * 1024 * 1024 * 1024:
                info.has_4gb_file = True

        # Detect EFI bootloaders
        for lp in lower_paths:
            if lp.endswith(("bootx64.efi", "bootaa64.efi", "bootia32.efi", "efiboot.img")):
                info.is_efi_bootable = True
                break
        if has_gpt:
            info.is_efi_bootable = True

        # Detect Windows installation ISO
        win_markers = [
            "sources/install.wim",
            "sources/install.esd",
            "sources/install.swm",
            "sources/boot.wim",
        ]
        for wm in win_markers:
            if wm in lower_paths:
                info.is_windows = True
                if "install." in wm:
                    info.windows_wim_path = wm
                break
        if "bootmgr" in lower_paths or "bootmgr.efi" in lower_paths:
            if "sources/boot.wim" in lower_paths:
                info.is_windows = True

        # Detect Linux bootloaders & live persistence support
        for lp in lower_paths:
            if "isolinux" in lp or "syslinux" in lp:
                info.has_syslinux = True
                info.is_bios_bootable = True
            if "grub.cfg" in lp or "/grub/" in lp:
                info.has_grub = True
            if lp.startswith(("casper/", "live/", "liveos/")):
                info.has_persistence_support = True

        if info.is_windows:
            info.boot_type_summary = "Windows ISO Image"
            info.detected_distro = "Windows"
            if info.has_4gb_file:
                info.notes.append(
                    f"Contains file > 4 GB ({info.largest_file_name}); NTFS recommended."
                )
        elif info.is_isohybrid:
            info.boot_type_summary = "ISOHybrid Image (ISO / DD)"
            if info.has_persistence_support:
                info.detected_distro = "Linux Live"
                info.notes.append("Live Linux persistence partition supported.")
        else:
            info.boot_type_summary = "ISO Image"
    else:
        info.is_dd_only = True
        info.is_efi_bootable = has_gpt
        info.is_bios_bootable = has_mbr
        info.volume_label = p.stem[:32].upper()
        info.boot_type_summary = "DD Disk Image"
        info.notes.append("Raw disk image detected; DD mode will be used.")

    return info


def compute_checksums(
    image_path: str,
    progress_cb: Optional[Callable[[float], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> Optional[Dict[str, str]]:
    """Compute MD5, SHA1, SHA256, and SHA512 in a single streaming pass."""
    p = Path(image_path)
    total = p.stat().st_size
    h_md5 = hashlib.md5()
    h_sha1 = hashlib.sha1()
    h_sha256 = hashlib.sha256()
    h_sha512 = hashlib.sha512()

    done = 0
    chunk_size = 4 * 1024 * 1024
    with p.open("rb") as f:
        while True:
            if cancel_check and cancel_check():
                return None
            buf = f.read(chunk_size)
            if not buf:
                break
            h_md5.update(buf)
            h_sha1.update(buf)
            h_sha256.update(buf)
            h_sha512.update(buf)
            done += len(buf)
            if progress_cb and total > 0:
                progress_cb(min(100.0, done * 100.0 / total))

    return {
        "md5": h_md5.hexdigest(),
        "sha1": h_sha1.hexdigest(),
        "sha256": h_sha256.hexdigest(),
        "sha512": h_sha512.hexdigest(),
    }
