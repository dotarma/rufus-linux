# Rufus 4.16.2445 — Linux 1:1 Replica (Python / PySide6)

A native Linux 1:1 UI and workflow replica of **Rufus 4.16.2445**, built with Python & PySide6 and backed by standard Linux disk utilities.

The dialog layouts, control hierarchy, English/Vietnamese localization tables (`en-US` / `vi-VN`), and iconography were reconstructed from `rufus-4.16.exe` using **REA (Reverse Engineer Anything)**.

## Features

- **1:1 Rufus 4.16.2445 UI** (`Drive Properties`, `Format Options`, `Status`, collapsible advanced sections, 4-icon Multi Toolbar, 3-pane status bar with elapsed timer)
- **Live Localization & Themes**: Switch between English (`en-US`) / Tiếng Việt (`vi-VN`) and **Light / Dark Mode** (persisted in `~/.config/rufus-linux/settings.json`)
- **All Core Dialogs**: Checksums (`MD5` / `SHA1` / `SHA256` / `SHA512`), live Log (`Clear` / `Save`), About & GPLv3 License, Settings, **Windows User Experience** (`autounattend.xml` generator), and **ISOHybrid Mode** (`ISO` vs `DD`)
- **Safe USB Device Detection**: Enumerates removable USB drives (plus optional `List USB Hard Drives`) via `lsblk` while strictly blocking internal OS disks (`/`, `/home`, `/boot`, NVMe, LVM)
- **Native Linux Flashing Backend** (elevated on demand via `pkexec`):
  - `ISO Image` file-copy mode (`parted` GPT/MBR + `mkfs.vfat`/`ntfs`/`exfat`/`udf`/`ext4` + `7z` extraction + `autorun.inf` + `autounattend.xml` + optional Linux Live `casper-rw` persistent partition)
  - `DD Image` mode (raw & `.gz`/`.bz2`/`.xz` compressed images)
  - Save USB device to `.img` / `.vhd`
  - Bad blocks check (`badblocks`, 1–4 passes)
  - **Safe Dry-Run mode** (`Ctrl+Alt+D` or Settings) to test the full flow without modifying any disk

## Requirements

- Python 3.10+
- `PySide6`
- Standard Linux utilities: `lsblk`, `parted`, `wipefs`, `mkfs.vfat`, `mkfs.ntfs`, `mkfs.exfat`, `mkfs.ext4`, `mkfs.udf`, `7z`, `badblocks`, `pkexec`

## Usage

```bash
python3 rufus_linux.py
```

### Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+L` | Toggle Log window |
| `F5` | Refresh USB devices |
| `Alt+F` | Toggle `List USB Hard Drives` |
| `Ctrl+Alt+U` | Toggle binary (1024) / decimal (1000) size units |
| `Ctrl+Alt+D` | Toggle Safe Dry-Run mode |
| `Ctrl+Alt+T` | Toggle Light / Dark Mode |

## License

GNU General Public License v3.0 (GPLv3). Original Rufus design & localization copyright © Pete Batard.
