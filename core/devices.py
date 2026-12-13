"""Linux block/USB device enumerator with strict OS-disk protection."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from typing import List, Optional


PROTECTED_MOUNTS = {"/", "/home", "/boot", "/boot/efi", "/var", "/usr", "/etc", "[SWAP]"}


@dataclass
class PartitionInfo:
    path: str
    size_bytes: int
    label: str
    fstype: str
    mountpoints: List[str] = field(default_factory=list)


@dataclass
class USBDevice:
    path: str                  # e.g. /dev/sda
    name: str                  # e.g. sda
    size_bytes: int
    vendor: str
    model: str
    serial: str
    tran: str                  # usb, nvme, sata, ...
    removable: bool
    hotplug: bool
    readonly: bool
    sector_size: int
    partitions: List[PartitionInfo] = field(default_factory=list)

    @property
    def size_human(self) -> str:
        return format_size(self.size_bytes)

    @property
    def primary_label(self) -> str:
        for p in self.partitions:
            if p.label:
                return p.label
        return ""

    @property
    def mountpoints(self) -> List[str]:
        mps: List[str] = []
        for p in self.partitions:
            for mp in p.mountpoints:
                if mp:
                    mps.append(mp)
        return mps

    @property
    def display_name(self) -> str:
        label = self.primary_label
        dev_title = " ".join(x for x in [self.vendor, self.model] if x).strip()
        if not dev_title:
            dev_title = "USB Storage Device"
        if label:
            return f"{label} ({self.path}) [{self.size_human}]"
        return f"{dev_title} ({self.path}) [{self.size_human}]"

    @property
    def detailed_description(self) -> str:
        dev_title = " ".join(x for x in [self.vendor, self.model] if x).strip() or "Generic USB"
        parts = f"{len(self.partitions)} partition(s)" if self.partitions else "No partitions"
        return f"{self.path} | {dev_title} | {self.size_human} | {self.sector_size}B/sector | {parts}"


def format_size(size_bytes: int, binary: bool = False) -> str:
    """Format size in Rufus style (1000-based by default, or 1024-based with Ctrl+Alt+U)."""
    base = 1024.0 if binary else 1000.0
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    val = float(max(0, size_bytes))
    for u in units:
        if val < base or u == units[-1]:
            if u == "B":
                return f"{int(val)} bytes"
            if val >= 100:
                return f"{val:.0f} {u}"
            if val >= 10:
                return f"{val:.1f} {u}"
            return f"{val:.2f} {u}"
        val /= base
    return f"{size_bytes} bytes"


def _collect_all_mountpoints(node: dict) -> List[str]:
    mps: List[str] = []
    for mp in node.get("mountpoints") or []:
        if mp:
            mps.append(mp)
    if node.get("mountpoint"):
        mps.append(node["mountpoint"])
    for child in node.get("children") or []:
        mps.extend(_collect_all_mountpoints(child))
    return mps


def _has_protected_mount(node: dict) -> bool:
    for mp in _collect_all_mountpoints(node):
        if mp in PROTECTED_MOUNTS:
            return True
    # Also reject any disk hosting LVM / crypt / dm-root volumes
    for child in node.get("children") or []:
        ctype = (child.get("type") or "").lower()
        fstype = (child.get("fstype") or "").lower()
        if ctype in {"lvm", "crypt", "dm"} or "lvm" in fstype:
            return True
        if _has_protected_mount(child):
            return True
    return False


def _parse_int(val: object, default: int = 0) -> int:
    try:
        return int(val)  # type: ignore[arg-type]
    except Exception:
        return default


def _parse_bool(val: object) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, int):
        return val != 0
    if isinstance(val, str):
        return val.strip().lower() in {"1", "true", "yes"}
    return False


def list_usb_devices(list_usb_hdd: bool = False) -> List[USBDevice]:
    """Enumerate safe target USB block devices using lsblk."""
    cmd = [
        "lsblk",
        "-J",
        "-b",
        "-p",
        "-o",
        "NAME,KNAME,SIZE,MODEL,VENDOR,SERIAL,TRAN,RM,HOTPLUG,TYPE,MOUNTPOINTS,LABEL,FSTYPE,RO,LOG-SEC",
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=5, check=True)
        data = json.loads(res.stdout)
    except Exception:
        return []

    devices: List[USBDevice] = []
    for dev in data.get("blockdevices", []):
        if (dev.get("type") or "").lower() != "disk":
            continue
        size = _parse_int(dev.get("size"), 0)
        if size <= 0:
            continue

        # Never allow any disk containing OS/system mounts or LVM
        if _has_protected_mount(dev):
            continue

        tran = (dev.get("tran") or "").strip().lower()
        rm = _parse_bool(dev.get("rm"))
        hotplug = _parse_bool(dev.get("hotplug"))
        ro = _parse_bool(dev.get("ro"))

        # Strict Rufus device filter:
        # - Default: removable USB/MMC drives (RM=1 and USB/MMC/SD, or hotplug removable)
        # - With "List USB Hard Drives": also include non-removable USB drives (TRAN=usb)
        is_usb = tran == "usb"
        is_removable_media = rm and (is_usb or tran in {"mmc", "sd", ""})
        is_usb_hdd = is_usb and (not rm or hotplug)

        if not (is_removable_media or (list_usb_hdd and is_usb_hdd)):
            continue

        parts: List[PartitionInfo] = []
        for ch in dev.get("children") or []:
            if (ch.get("type") or "").lower() != "part":
                continue
            mps = [m for m in (ch.get("mountpoints") or []) if m]
            parts.append(
                PartitionInfo(
                    path=ch.get("name") or "",
                    size_bytes=_parse_int(ch.get("size"), 0),
                    label=(ch.get("label") or "").strip(),
                    fstype=(ch.get("fstype") or "").strip(),
                    mountpoints=mps,
                )
            )

        path = dev.get("name") or ""
        kname = (dev.get("kname") or path).split("/")[-1]
        devices.append(
            USBDevice(
                path=path,
                name=kname,
                size_bytes=size,
                vendor=(dev.get("vendor") or "").strip(),
                model=(dev.get("model") or "").strip(),
                serial=(dev.get("serial") or "").strip(),
                tran=tran or "usb",
                removable=rm,
                hotplug=hotplug,
                readonly=ro,
                sector_size=_parse_int(dev.get("log-sec"), 512) or 512,
                partitions=parts,
            )
        )
    return devices
