#!/usr/bin/env python3
"""Rufus 4.16.2445 — Linux 1:1 Replica (Python / PySide6)."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.main_window import RufusMainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Rufus Linux Replica")
    app.setStyle("Fusion")
    win = RufusMainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
