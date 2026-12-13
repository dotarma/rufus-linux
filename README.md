# rufus-linux

A Linux replica of **Rufus 4.16** built with Python and PySide6.

| Light Mode | Dark Mode |
| :---: | :---: |
| ![Light Mode](assets/preview/light.png) | ![Dark Mode](assets/preview/dark.png) |

## Features

- Rufus 4.16 UI with **Light / Dark Mode** and **English / Tiếng Việt**
- Safe USB detection via `lsblk` (excludes OS disks)
- **ISO mode** (FAT32, NTFS, exFAT, UDF, ext4 + GPT/MBR) and **DD mode**
- Windows `autounattend.xml` customization, Linux Live persistence, checksums, bad blocks check, and disk image backup
- **Dry-Run mode** for testing without writing to USB
- **Experimental Settings** (opt-in via Settings): flash to a single USB partition, or reserve unallocated free space at the end of the USB

## Requirements

- Python 3.10+, `PySide6`
- `lsblk`, `parted`, `wipefs`, `mkfs.*`, `7z`, `badblocks`, `pkexec`

## Run

```bash
python3 rufus_linux.py
```

## Shortcuts

- `Ctrl+L` — Toggle log
- `Ctrl+Alt+T` — Toggle Light / Dark mode
- `Ctrl+Alt+D` — Toggle Dry-Run mode
- `Alt+F` — Toggle USB Hard Drives
- `F5` — Refresh devices

## License

GPLv3
