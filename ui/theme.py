"""Light & Dark theme definitions and persistence for Rufus Linux Replica."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

CONFIG_PATH = Path.home() / ".config" / "rufus-linux" / "settings.json"
FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
_FONTS_LOADED = False

DEFAULT_FONT_FAMILIES = [
    "Segoe UI",
    "Segoe UI Variable",
    "Segoe UI Symbol",
    "Selawik",
    "Noto Sans",
    "Liberation Sans",
]

LIGHT_QSS = """
QWidget {
    font-family: "Segoe UI", "Segoe UI Variable", "Segoe UI Symbol", "Selawik", "Noto Sans", "Liberation Sans", sans-serif;
    font-size: 9pt;
}
QMainWindow, QDialog, QWidget#CentralWidget {
    background-color: #F0F0F0;
    color: #111111;
}
QLabel {
    color: #111111;
    background: transparent;
}
QLabel#SectionHeader {
    color: #003399;
    font-weight: 600;
    font-size: 9.5pt;
}
QFrame#SectionLine {
    color: #D0D0D0;
    background-color: #D0D0D0;
    max-height: 1px;
}
QGroupBox {
    color: #111111;
    border: 1px solid #C8C8C8;
    border-radius: 2px;
    margin-top: 8px;
    padding-top: 6px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 8px;
    padding: 0 4px;
}
QGroupBox#ExperimentalGroup {
    border: 1px solid #D97706;
}
QGroupBox#ExperimentalGroup::title {
    color: #B45309;
    font-weight: 700;
}
QComboBox, QLineEdit, QSpinBox, QPlainTextEdit, QTextBrowser {
    background-color: #FFFFFF;
    color: #111111;
    border: 1px solid #ADADAD;
    border-radius: 2px;
    padding: 3px 6px;
}
QComboBox, QLineEdit {
    min-height: 20px;
}
QComboBox:disabled, QLineEdit:disabled {
    background-color: #EAEAEA;
    color: #777777;
}
QComboBox:focus, QLineEdit:focus {
    border: 1px solid #0078D7;
}
QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #111111;
    selection-background-color: #0078D7;
    selection-color: #FFFFFF;
    border: 1px solid #ADADAD;
}
QPushButton {
    background-color: #E1E1E1;
    color: #111111;
    border: 1px solid #ADADAD;
    border-radius: 2px;
    padding: 4px 10px;
    min-height: 20px;
}
QPushButton:hover {
    background-color: #E5F1FB;
    border: 1px solid #0078D7;
}
QPushButton:pressed {
    background-color: #CCE4F7;
}
QPushButton:disabled {
    background-color: #EAEAEA;
    color: #888888;
    border: 1px solid #CCCCCC;
}
QPushButton#ToggleLink {
    background: transparent;
    border: none;
    text-align: left;
    color: #111111;
    padding: 2px 0px;
}
QPushButton#ToggleLink:hover {
    color: #003399;
}
QToolButton#IconBtn {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 2px;
    padding: 2px;
    color: #111111;
}
QToolButton#IconBtn:hover {
    background-color: #E5F1FB;
    border: 1px solid #0078D7;
}
QCheckBox, QRadioButton {
    spacing: 6px;
    color: #111111;
}
QProgressBar#RufusProgress {
    border: 1px solid #BCBCBC;
    background-color: #E6E6E6;
    text-align: center;
    color: #111111;
    font-weight: 600;
    min-height: 20px;
    max-height: 20px;
}
QProgressBar#RufusProgress::chunk {
    background-color: #06B025;
}
QProgressBar#RufusProgress[state="error"]::chunk {
    background-color: #D93025;
}
QStatusBar {
    background-color: #F0F0F0;
    border-top: 1px solid #D0D0D0;
    color: #222222;
}
QStatusBar::item {
    border: none;
}
QMenu {
    background-color: #FFFFFF;
    color: #111111;
    border: 1px solid #B0B0B0;
}
QMenu::item:selected {
    background-color: #0078D7;
    color: #FFFFFF;
}
QPlainTextEdit#MonoView, QLineEdit#MonoView {
    font-family: "JetBrainsMono Nerd Font", "Noto Sans Mono", "Liberation Mono", monospace;
    font-size: 9pt;
}
QToolTip {
    background-color: #FFFFE1;
    color: #111111;
    border: 1px solid #767676;
    padding: 3px;
}
"""

DARK_QSS = """
QWidget {
    font-family: "Segoe UI", "Segoe UI Variable", "Segoe UI Symbol", "Selawik", "Noto Sans", "Liberation Sans", sans-serif;
    font-size: 9pt;
}
QMainWindow, QDialog, QWidget#CentralWidget {
    background-color: #202020;
    color: #F3F3F3;
}
QLabel {
    color: #F3F3F3;
    background: transparent;
}
QLabel#SectionHeader {
    color: #60CDFF;
    font-weight: 600;
    font-size: 9.5pt;
}
QFrame#SectionLine {
    color: #3D3D3D;
    background-color: #3D3D3D;
    max-height: 1px;
}
QGroupBox {
    color: #F3F3F3;
    border: 1px solid #444444;
    border-radius: 2px;
    margin-top: 8px;
    padding-top: 6px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 8px;
    padding: 0 4px;
}
QGroupBox#ExperimentalGroup {
    border: 1px solid #F59E0B;
}
QGroupBox#ExperimentalGroup::title {
    color: #F59E0B;
    font-weight: 700;
}
QComboBox, QLineEdit, QSpinBox, QPlainTextEdit, QTextBrowser {
    background-color: #2B2B2B;
    color: #F3F3F3;
    border: 1px solid #4A4A4A;
    border-radius: 2px;
    padding: 3px 6px;
}
QComboBox, QLineEdit {
    min-height: 20px;
}
QComboBox:disabled, QLineEdit:disabled {
    background-color: #252525;
    color: #7A7A7A;
    border: 1px solid #383838;
}
QComboBox:focus, QLineEdit:focus {
    border: 1px solid #60CDFF;
}
QComboBox QAbstractItemView {
    background-color: #2B2B2B;
    color: #F3F3F3;
    selection-background-color: #005FB8;
    selection-color: #FFFFFF;
    border: 1px solid #4A4A4A;
}
QPushButton {
    background-color: #333333;
    color: #F3F3F3;
    border: 1px solid #4E4E4E;
    border-radius: 2px;
    padding: 4px 10px;
    min-height: 20px;
}
QPushButton:hover {
    background-color: #3D3D3D;
    border: 1px solid #60CDFF;
}
QPushButton:pressed {
    background-color: #282828;
}
QPushButton:disabled {
    background-color: #282828;
    color: #6E6E6E;
    border: 1px solid #3A3A3A;
}
QPushButton#ToggleLink {
    background: transparent;
    border: none;
    text-align: left;
    color: #E0E0E0;
    padding: 2px 0px;
}
QPushButton#ToggleLink:hover {
    color: #60CDFF;
}
QToolButton#IconBtn {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 2px;
    padding: 2px;
    color: #F3F3F3;
}
QToolButton#IconBtn:hover {
    background-color: #383838;
    border: 1px solid #60CDFF;
}
QCheckBox, QRadioButton {
    spacing: 6px;
    color: #F3F3F3;
}
QCheckBox:disabled, QRadioButton:disabled {
    color: #7A7A7A;
}
QProgressBar#RufusProgress {
    border: 1px solid #4A4A4A;
    background-color: #2E2E2E;
    text-align: center;
    color: #FFFFFF;
    font-weight: 600;
    min-height: 20px;
    max-height: 20px;
}
QProgressBar#RufusProgress::chunk {
    background-color: #16A34A;
}
QProgressBar#RufusProgress[state="error"]::chunk {
    background-color: #DC2626;
}
QStatusBar {
    background-color: #1A1A1A;
    border-top: 1px solid #3A3A3A;
    color: #CCCCCC;
}
QStatusBar::item {
    border: none;
}
QMenu {
    background-color: #2B2B2B;
    color: #F3F3F3;
    border: 1px solid #4A4A4A;
}
QMenu::item:selected {
    background-color: #005FB8;
    color: #FFFFFF;
}
QPlainTextEdit#MonoView, QLineEdit#MonoView {
    font-family: "JetBrainsMono Nerd Font", "Noto Sans Mono", "Liberation Mono", monospace;
    font-size: 9pt;
}
QToolTip {
    background-color: #2D2D2D;
    color: #F3F3F3;
    border: 1px solid #60CDFF;
    padding: 3px;
}
QSlider::groove:horizontal {
    height: 4px;
    background: #444444;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #60CDFF;
    width: 12px;
    margin: -4px 0;
    border-radius: 6px;
}
"""


def load_app_settings() -> dict:
    defaults = {
        "theme": "light",
        "exp_flash_partition": False,
        "exp_ask_free_space": False,
    }
    try:
        if CONFIG_PATH.exists():
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                defaults.update(data)
    except Exception:
        pass
    if defaults.get("theme") not in {"light", "dark"}:
        defaults["theme"] = "light"
    defaults["exp_flash_partition"] = bool(defaults.get("exp_flash_partition", False))
    defaults["exp_ask_free_space"] = bool(defaults.get("exp_ask_free_space", False))
    return defaults


def save_app_settings(updates: dict) -> None:
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        data = load_app_settings()
        data.update(updates)
        CONFIG_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass


def load_saved_theme() -> str:
    return str(load_app_settings().get("theme", "light"))


def save_theme(theme: str) -> None:
    save_app_settings({"theme": theme})


def _build_palette(theme: str) -> QPalette:
    pal = QPalette()
    if theme == "dark":
        pal.setColor(QPalette.Window, QColor("#202020"))
        pal.setColor(QPalette.WindowText, QColor("#F3F3F3"))
        pal.setColor(QPalette.Base, QColor("#2B2B2B"))
        pal.setColor(QPalette.AlternateBase, QColor("#252525"))
        pal.setColor(QPalette.Text, QColor("#F3F3F3"))
        pal.setColor(QPalette.Button, QColor("#333333"))
        pal.setColor(QPalette.ButtonText, QColor("#F3F3F3"))
        pal.setColor(QPalette.Highlight, QColor("#005FB8"))
        pal.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
        pal.setColor(QPalette.ToolTipBase, QColor("#2D2D2D"))
        pal.setColor(QPalette.ToolTipText, QColor("#F3F3F3"))
        pal.setColor(QPalette.PlaceholderText, QColor("#888888"))
        pal.setColor(QPalette.Disabled, QPalette.Text, QColor("#7A7A7A"))
        pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#6E6E6E"))
    else:
        pal.setColor(QPalette.Window, QColor("#F0F0F0"))
        pal.setColor(QPalette.WindowText, QColor("#111111"))
        pal.setColor(QPalette.Base, QColor("#FFFFFF"))
        pal.setColor(QPalette.AlternateBase, QColor("#F5F5F5"))
        pal.setColor(QPalette.Text, QColor("#111111"))
        pal.setColor(QPalette.Button, QColor("#E1E1E1"))
        pal.setColor(QPalette.ButtonText, QColor("#111111"))
        pal.setColor(QPalette.Highlight, QColor("#0078D7"))
        pal.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
        pal.setColor(QPalette.ToolTipBase, QColor("#FFFFE1"))
        pal.setColor(QPalette.ToolTipText, QColor("#111111"))
    return pal


def load_app_fonts(app: QApplication) -> str:
    """Load any local font files from assets/fonts and set Segoe UI (9pt) as default app font."""
    global _FONTS_LOADED
    if not _FONTS_LOADED and FONTS_DIR.is_dir():
        for ext in ("*.ttf", "*.otf", "*.ttc"):
            for fp in sorted(FONTS_DIR.glob(ext)):
                QFontDatabase.addApplicationFont(str(fp))
        _FONTS_LOADED = True

    font = QFont("Segoe UI", 9)
    font.setFamilies(DEFAULT_FONT_FAMILIES)
    font.setStyleStrategy(QFont.PreferAntialias)
    app.setFont(font)
    return font.family()


def apply_theme(app: QApplication, theme: str) -> None:
    """Apply 'light' or 'dark' theme and Segoe UI default font across the entire QApplication."""
    load_app_fonts(app)
    theme = "dark" if theme == "dark" else "light"
    app.setPalette(_build_palette(theme))
    app.setStyleSheet(DARK_QSS if theme == "dark" else LIGHT_QSS)
