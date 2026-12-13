"""1:1 PySide6 Replica of Rufus 4.16.2445 Main Window (IDD_DIALOG @ 0x2290c0)."""

from __future__ import annotations

import os
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QPointF, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QKeySequence, QPainter, QPen, QPixmap, QPolygonF, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSlider,
    QStatusBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QFileDialog,
)

from core.devices import PartitionInfo, USBDevice, format_size, list_usb_devices
from core.flasher import ChecksumWorker, FlashWorker
from core.iso_inspector import ImageInfo, inspect_image
from core.loc import LANGUAGES, Localizer
from core.wue_generator import generate_autounattend_xml
from ui.dialogs import (
    AboutDialog,
    ChecksumsDialog,
    IsoHybridDialog,
    LeaveFreeSpaceDialog,
    LogDialog,
    SettingsDialog,
    WindowsUserExperienceDialog,
)
from ui.theme import apply_theme, load_app_settings, save_app_settings, save_theme

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"


def _theme_icon(is_dark: bool) -> QIcon:
    """Draw a crisp 24x24 sun (in dark mode) or crescent moon (in light mode) icon matching Rufus icons."""
    pm = QPixmap(24, 24)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    stroke = QColor("#60CDFF" if is_dark else "#2B74B5")
    pen = QPen(stroke, 1.8)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    if is_dark:
        # Sun icon (click to switch to Light)
        p.drawEllipse(8, 8, 8, 8)
        for x1, y1, x2, y2 in [
            (12, 3, 12, 5), (12, 19, 12, 21),
            (3, 12, 5, 12), (19, 12, 21, 12),
            (5.6, 5.6, 7.0, 7.0), (17.0, 17.0, 18.4, 18.4),
            (18.4, 5.6, 17.0, 7.0), (7.0, 17.0, 5.6, 18.4),
        ]:
            p.drawLine(int(x1), int(y1), int(x2), int(y2))
    else:
        # Crescent moon icon (click to switch to Dark)
        p.setBrush(Qt.NoBrush)
        p.drawArc(5, 5, 14, 14, 65 * 16, 235 * 16)
        p.drawArc(9, 4, 11, 12, 130 * 16, 145 * 16)
    p.end()
    return QIcon(pm)


def _refresh_icon(is_dark: bool) -> QIcon:
    """Draw a crisp 24x24 circular refresh arrow icon matching Rufus toolbar icons."""
    pm = QPixmap(24, 24)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    stroke = QColor("#60CDFF" if is_dark else "#2B74B5")
    pen = QPen(stroke, 1.8)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.drawArc(5, 5, 14, 14, 40 * 16, 285 * 16)
    # Arrowhead at top-right of the arc
    p.setBrush(stroke)
    arrow = QPolygonF([QPointF(19.5, 4.5), QPointF(19.5, 9.8), QPointF(14.5, 9.2)])
    p.drawPolygon(arrow)
    p.end()
    return QIcon(pm)


def _icon(name: str) -> QIcon:
    p = ASSETS_DIR / name
    return QIcon(str(p)) if p.exists() else QIcon()


class SectionHeader(QWidget):
    """Win32 Rufus blue section title + right horizontal separator."""

    def __init__(self, text: str) -> None:
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 4, 0, 2)
        row.setSpacing(8)
        self.lbl = QLabel(text)
        self.lbl.setObjectName("SectionHeader")
        line = QFrame()
        line.setObjectName("SectionLine")
        line.setFrameShape(QFrame.HLine)
        line.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        row.addWidget(self.lbl)
        row.addWidget(line, 1)

    def setText(self, text: str) -> None:
        self.lbl.setText(text)


class RufusMainWindow(QMainWindow):
    """Exact 1:1 layout and interaction model of Rufus 4.16.2445 on Linux."""

    def __init__(self) -> None:
        super().__init__()
        self.loc = Localizer("en-US")
        self.devices: List[USBDevice] = []
        self.current_image: Optional[ImageInfo] = None
        saved = load_app_settings()
        self.binary_units = False
        self.dry_run = False
        self.theme = str(saved.get("theme", "light"))
        self.exp_flash_partition = bool(saved.get("exp_flash_partition", False))
        self.exp_ask_free_space = bool(saved.get("exp_ask_free_space", False))
        self._busy = False
        self._start_ts: float = 0.0
        self._flash_worker: Optional[FlashWorker] = None
        self._hash_worker: Optional[ChecksumWorker] = None

        self.setWindowTitle("Rufus 4.16.2445")
        self.setWindowIcon(_icon("rufus_icon.png"))
        self.setFixedWidth(438)

        self.log_dialog = LogDialog(self.loc, self)

        self._build_ui()
        self._build_shortcuts()
        self.set_theme(self.theme, persist=False)
        self._update_experimental_ui()
        self._retranslate()
        self._log_startup_banner()

        # Initial USB scan + periodic hotplug polling (every 2s when idle)
        self.refresh_devices(force_log=True)
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(2000)
        self._poll_timer.timeout.connect(self._poll_devices)
        self._poll_timer.start()

        # Elapsed timer for bottom-right status pane
        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(1000)
        self._elapsed_timer.timeout.connect(self._tick_elapsed)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("CentralWidget")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(12, 8, 12, 10)
        root.setSpacing(6)

        # ==================== DRIVE PROPERTIES ====================
        self.hdr_drive = SectionHeader("Drive Properties")
        root.addWidget(self.hdr_drive)

        # Device (id=2000, 1001, 1024)
        self.lbl_device = QLabel("Device")
        root.addWidget(self.lbl_device)
        dev_row = QHBoxLayout()
        dev_row.setSpacing(6)
        self.cmb_device = QComboBox()
        self.cmb_device.currentIndexChanged.connect(self._on_device_changed)
        self.btn_refresh_dev = QToolButton()
        self.btn_refresh_dev.setObjectName("IconBtn")
        self.btn_refresh_dev.setIconSize(QSize(20, 20))
        self.btn_refresh_dev.setFixedSize(26, 26)
        self.btn_refresh_dev.clicked.connect(lambda: self.refresh_devices(force_log=True))
        self.btn_save_img = QToolButton()
        self.btn_save_img.setObjectName("IconBtn")
        self.btn_save_img.setIcon(_icon("tb24_4.png"))
        self.btn_save_img.setIconSize(QSize(20, 20))
        self.btn_save_img.setFixedSize(26, 26)
        self.btn_save_img.clicked.connect(self._on_save_disk_image)
        dev_row.addWidget(self.cmb_device, 1)
        dev_row.addWidget(self.btn_refresh_dev)
        dev_row.addWidget(self.btn_save_img)
        root.addLayout(dev_row)

        # Experimental: Target partition selector (only visible when enabled in EXPERIMENTAL SETTINGS)
        self.part_target_container = QWidget()
        pt_target_v = QVBoxLayout(self.part_target_container)
        pt_target_v.setContentsMargins(0, 2, 0, 0)
        pt_target_v.setSpacing(3)
        self.lbl_target_part = QLabel("Target partition (Experimental)")
        self.cmb_target_part = QComboBox()
        self.cmb_target_part.currentIndexChanged.connect(self._on_target_part_changed)
        pt_target_v.addWidget(self.lbl_target_part)
        pt_target_v.addWidget(self.cmb_target_part)
        self.part_target_container.setVisible(False)
        root.addWidget(self.part_target_container)

        # Boot selection (id=2015, 1011, 1025, 1014)
        self.lbl_boot = QLabel("Boot selection")
        root.addWidget(self.lbl_boot)
        boot_row = QHBoxLayout()
        boot_row.setSpacing(6)
        self.cmb_boot = QComboBox()
        self.cmb_boot.currentIndexChanged.connect(self._on_boot_changed)
        self.btn_checksum = QToolButton()
        self.btn_checksum.setObjectName("IconBtn")
        self.btn_checksum.setIcon(_icon("tb24_5.png"))
        self.btn_checksum.setIconSize(QSize(20, 20))
        self.btn_checksum.setFixedSize(26, 26)
        self.btn_checksum.setEnabled(False)
        self.btn_checksum.clicked.connect(self._on_compute_checksums)
        self.btn_select = QPushButton("SELECT")
        self.btn_select.setFixedWidth(78)
        self.btn_select.clicked.connect(self._on_select_image)
        boot_row.addWidget(self.cmb_boot, 1)
        boot_row.addWidget(self.btn_checksum)
        boot_row.addWidget(self.btn_select)
        root.addLayout(boot_row)

        # Image option (Windows) OR Persistent partition size (Linux Live)
        self.img_opt_container = QWidget()
        img_opt_v = QVBoxLayout(self.img_opt_container)
        img_opt_v.setContentsMargins(0, 2, 0, 0)
        img_opt_v.setSpacing(4)
        self.lbl_img_opt = QLabel("Image option")
        img_opt_v.addWidget(self.lbl_img_opt)

        self.cmb_img_opt = QComboBox()
        img_opt_v.addWidget(self.cmb_img_opt)

        # Persistent partition row (id=1027, 1018, 1019)
        self.persist_widget = QWidget()
        pr = QHBoxLayout(self.persist_widget)
        pr.setContentsMargins(0, 0, 0, 0)
        pr.setSpacing(6)
        self.sld_persist = QSlider(Qt.Horizontal)
        self.sld_persist.setRange(0, 0)
        self.sld_persist.valueChanged.connect(self._on_persist_slider)
        self.ed_persist = QLineEdit("No persistence")
        self.ed_persist.setFixedWidth(84)
        self.ed_persist.setAlignment(Qt.AlignRight)
        self.ed_persist.editingFinished.connect(self._on_persist_edit)
        self.cmb_persist_unit = QComboBox()
        self.cmb_persist_unit.addItems(["MB", "GB"])
        self.cmb_persist_unit.setFixedWidth(56)
        self.cmb_persist_unit.currentIndexChanged.connect(self._on_persist_unit_changed)
        pr.addWidget(self.sld_persist, 1)
        pr.addWidget(self.ed_persist)
        pr.addWidget(self.cmb_persist_unit)
        img_opt_v.addWidget(self.persist_widget)

        self.img_opt_container.setVisible(False)
        root.addWidget(self.img_opt_container)

        # Partition scheme & Target system (2 columns: id=2001/1004, id=2013/1017)
        pt_grid = QGridLayout()
        pt_grid.setHorizontalSpacing(14)
        pt_grid.setVerticalSpacing(3)
        self.lbl_part_scheme = QLabel("Partition scheme")
        self.lbl_target_sys = QLabel("Target system")
        self.cmb_part_scheme = QComboBox()
        self.cmb_part_scheme.addItems(["MBR", "GPT"])
        self.cmb_part_scheme.setCurrentIndex(1)  # GPT default
        self.cmb_part_scheme.currentIndexChanged.connect(self._on_part_scheme_changed)
        self.cmb_target_sys = QComboBox()
        pt_grid.addWidget(self.lbl_part_scheme, 0, 0)
        pt_grid.addWidget(self.lbl_target_sys, 0, 1)
        pt_grid.addWidget(self.cmb_part_scheme, 1, 0)
        pt_grid.addWidget(self.cmb_target_sys, 1, 1)
        pt_grid.setColumnStretch(0, 1)
        pt_grid.setColumnStretch(1, 1)
        root.addLayout(pt_grid)

        # Advanced drive properties (collapsible id=1028 -> 1022, 1020, 1021)
        self.btn_adv_drive = QPushButton("▼ Show advanced drive properties")
        self.btn_adv_drive.setObjectName("ToggleLink")
        self.btn_adv_drive.setCursor(Qt.PointingHandCursor)
        self.btn_adv_drive.clicked.connect(self._toggle_adv_drive)
        root.addWidget(self.btn_adv_drive)

        self.adv_drive_box = QWidget()
        adv_dl = QVBoxLayout(self.adv_drive_box)
        adv_dl.setContentsMargins(4, 0, 0, 2)
        adv_dl.setSpacing(4)
        self.chk_usb_hdd = QCheckBox("List USB Hard Drives")
        self.chk_usb_hdd.toggled.connect(lambda _: self.refresh_devices(force_log=True))
        self.chk_old_bios = QCheckBox("Add fixes for old BIOSes (extra partition, align, etc.)")
        self.chk_old_bios.toggled.connect(self._sync_target_system)
        self.chk_uefi_val = QCheckBox("Enable runtime UEFI media validation")
        adv_dl.addWidget(self.chk_usb_hdd)
        adv_dl.addWidget(self.chk_old_bios)
        adv_dl.addWidget(self.chk_uefi_val)
        self.adv_drive_box.setVisible(False)
        root.addWidget(self.adv_drive_box)

        # ==================== FORMAT OPTIONS ====================
        self.hdr_format = SectionHeader("Format Options")
        root.addWidget(self.hdr_format)

        # Volume label (id=2004, 1007)
        self.lbl_vol_label = QLabel("Volume label")
        root.addWidget(self.lbl_vol_label)
        self.ed_vol_label = QLineEdit()
        root.addWidget(self.ed_vol_label)

        # File system & Cluster size (id=2002/1002, id=2003/1005)
        fs_grid = QGridLayout()
        fs_grid.setHorizontalSpacing(14)
        fs_grid.setVerticalSpacing(3)
        self.lbl_fs = QLabel("File system")
        self.lbl_cluster = QLabel("Cluster size")
        self.cmb_fs = QComboBox()
        self.cmb_fs.currentIndexChanged.connect(self._on_fs_changed)
        self.cmb_cluster = QComboBox()
        fs_grid.addWidget(self.lbl_fs, 0, 0)
        fs_grid.addWidget(self.lbl_cluster, 0, 1)
        fs_grid.addWidget(self.cmb_fs, 1, 0)
        fs_grid.addWidget(self.cmb_cluster, 1, 1)
        fs_grid.setColumnStretch(0, 1)
        fs_grid.setColumnStretch(1, 1)
        root.addLayout(fs_grid)

        # Advanced format options (collapsible id=1029 -> 1008, 1015, 1009, 1012)
        self.btn_adv_fmt = QPushButton("▼ Show advanced format options")
        self.btn_adv_fmt.setObjectName("ToggleLink")
        self.btn_adv_fmt.setCursor(Qt.PointingHandCursor)
        self.btn_adv_fmt.clicked.connect(self._toggle_adv_fmt)
        root.addWidget(self.btn_adv_fmt)

        self.adv_fmt_box = QWidget()
        adv_fl = QVBoxLayout(self.adv_fmt_box)
        adv_fl.setContentsMargins(4, 0, 0, 2)
        adv_fl.setSpacing(4)
        self.chk_quick = QCheckBox("Quick format")
        self.chk_quick.setChecked(True)
        self.chk_ext_label = QCheckBox("Create extended label and icon files")
        self.chk_ext_label.setChecked(True)
        bb_row = QHBoxLayout()
        bb_row.setSpacing(8)
        self.chk_bad_blocks = QCheckBox("Check device for bad blocks")
        self.cmb_passes = QComboBox()
        self.cmb_passes.setEnabled(False)
        self.chk_bad_blocks.toggled.connect(self.cmb_passes.setEnabled)
        bb_row.addWidget(self.chk_bad_blocks, 1)
        bb_row.addWidget(self.cmb_passes, 1)
        adv_fl.addWidget(self.chk_quick)
        adv_fl.addWidget(self.chk_ext_label)
        adv_fl.addLayout(bb_row)
        self.adv_fmt_box.setVisible(False)
        root.addWidget(self.adv_fmt_box)

        # ==================== STATUS ====================
        self.hdr_status = SectionHeader("Status")
        root.addWidget(self.hdr_status)

        self.progress = QProgressBar()
        self.progress.setObjectName("RufusProgress")
        self.progress.setRange(0, 1000)
        self.progress.setValue(1000)
        self.progress.setFormat("READY")
        root.addWidget(self.progress)

        root.addSpacing(6)

        # ==================== BOTTOM TOOLBAR + START/CLOSE ====================
        bottom = QHBoxLayout()
        bottom.setSpacing(4)

        # Multi Toolbar (exact Rufus 4 icons: Language, About, Settings, Log)
        self.btn_lang = QToolButton()
        self.btn_lang.setObjectName("IconBtn")
        self.btn_lang.setIcon(_icon("tb24_0.png"))
        self.btn_lang.setIconSize(QSize(20, 20))
        self.btn_lang.setFixedSize(28, 28)
        self.btn_lang.clicked.connect(self._show_lang_menu)

        self.btn_about = QToolButton()
        self.btn_about.setObjectName("IconBtn")
        self.btn_about.setIcon(_icon("tb24_1.png"))
        self.btn_about.setIconSize(QSize(20, 20))
        self.btn_about.setFixedSize(28, 28)
        self.btn_about.clicked.connect(lambda: AboutDialog(self.loc, self).exec())

        self.btn_settings = QToolButton()
        self.btn_settings.setObjectName("IconBtn")
        self.btn_settings.setIcon(_icon("tb24_2.png"))
        self.btn_settings.setIconSize(QSize(20, 20))
        self.btn_settings.setFixedSize(28, 28)
        self.btn_settings.clicked.connect(self._open_settings)

        self.btn_log = QToolButton()
        self.btn_log.setObjectName("IconBtn")
        self.btn_log.setIcon(_icon("tb24_3.png"))
        self.btn_log.setIconSize(QSize(20, 20))
        self.btn_log.setFixedSize(28, 28)
        self.btn_log.clicked.connect(self._toggle_log)

        self.btn_theme = QToolButton()
        self.btn_theme.setObjectName("IconBtn")
        self.btn_theme.setIconSize(QSize(20, 20))
        self.btn_theme.setFixedSize(28, 28)
        self.btn_theme.clicked.connect(self._toggle_theme)

        for b in (self.btn_lang, self.btn_about, self.btn_settings, self.btn_log, self.btn_theme):
            bottom.addWidget(b)

        bottom.addStretch()

        self.btn_start = QPushButton("START")
        self.btn_start.setFixedWidth(84)
        self.btn_start.setDefault(True)
        self.btn_start.clicked.connect(self._on_start_clicked)
        self.btn_close = QPushButton("CLOSE")
        self.btn_close.setFixedWidth(84)
        self.btn_close.clicked.connect(self.close)
        bottom.addWidget(self.btn_start)
        bottom.addSpacing(4)
        bottom.addWidget(self.btn_close)
        root.addLayout(bottom)

        # ==================== 3-PANE STATUS BAR ====================
        sb = QStatusBar()
        self.setStatusBar(sb)
        self.sb_left = QLabel("0 devices found")
        self.sb_mid = QLabel("")
        self.sb_mid.setAlignment(Qt.AlignCenter)
        self.sb_right = QLabel("00:00:00")
        self.sb_right.setAlignment(Qt.AlignRight)
        self.sb_right.setFixedWidth(68)
        sb.addWidget(self.sb_left, 1)
        sb.addPermanentWidget(self.sb_mid)
        sb.addPermanentWidget(self.sb_right)

        # Populate initial dropdowns
        self._populate_boot_options()
        self._populate_filesystems()
        self._sync_target_system()
        self.adjustSize()

    def _build_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self._toggle_log)
        QShortcut(QKeySequence("F5"), self, activated=lambda: self.refresh_devices(force_log=True))
        QShortcut(QKeySequence("Alt+F"), self, activated=self._cheat_usb_hdd)
        QShortcut(QKeySequence("Ctrl+Alt+U"), self, activated=self._cheat_binary_units)
        QShortcut(QKeySequence("Ctrl+Alt+D"), self, activated=self._cheat_dry_run)
        QShortcut(QKeySequence("Ctrl+Alt+T"), self, activated=self._toggle_theme)

    # ------------------------------------------------------------ i18n
    def _retranslate(self) -> None:
        L = self.loc
        self.hdr_drive.setText(L.get("IDS_DRIVE_PROPERTIES_TXT", "Drive Properties"))
        self.lbl_device.setText(L.get("IDS_DEVICE_TXT", "Device"))
        self.lbl_target_part.setText(
            "Phân vùng đích (Experimental)"
            if L.lang == "vi-VN"
            else "Target partition (Experimental)"
        )
        self.lbl_boot.setText(L.get("IDS_BOOT_SELECTION_TXT", "Boot selection"))
        self.btn_select.setText(L.get("IDC_SELECT", "SELECT").upper())
        self.lbl_part_scheme.setText(L.get("IDS_PARTITION_TYPE_TXT", "Partition scheme"))
        self.lbl_target_sys.setText(L.get("IDS_TARGET_SYSTEM_TXT", "Target system"))
        self.chk_usb_hdd.setText(L.get("IDC_LIST_USB_HDD", "List USB Hard Drives"))
        self.chk_old_bios.setText(L.get("IDC_OLD_BIOS_FIXES", "Add fixes for old BIOSes (extra partition, align, etc.)"))
        self.chk_uefi_val.setText(L.get("IDC_UEFI_MEDIA_VALIDATION", "Enable runtime UEFI media validation"))

        self.hdr_format.setText(L.get("IDS_FORMAT_OPTIONS_TXT", "Format Options"))
        self.lbl_vol_label.setText(L.get("IDS_LABEL_TXT", "Volume label"))
        self.lbl_fs.setText(L.get("IDS_FILE_SYSTEM_TXT", "File system"))
        self.lbl_cluster.setText(L.get("IDS_CLUSTER_SIZE_TXT", "Cluster size"))
        self.chk_quick.setText(L.get("IDC_QUICK_FORMAT", "Quick format"))
        self.chk_ext_label.setText(L.get("IDC_EXTENDED_LABEL", "Create extended label and icon files"))
        self.chk_bad_blocks.setText(L.get("IDC_BAD_BLOCKS", "Check device for bad blocks"))

        self.hdr_status.setText(L.get("IDS_STATUS_TXT", "Status"))
        self.btn_start.setText(
            L.get("MSG_007", "CANCEL").upper() if self._busy else L.get("IDC_START", "START").upper()
        )
        self.btn_close.setText(L.get("IDCANCEL", "CLOSE").upper())

        self._update_toggle_texts()

        # Tooltips (exact MSG_* strings from rufus.loc)
        self.btn_refresh_dev.setToolTip(
            "Làm mới danh sách thiết bị & phân vùng (F5)"
            if L.lang == "vi-VN"
            else "Refresh devices and partitions (F5)"
        )
        self.btn_save_img.setToolTip(L.get("MSG_304", "Create a disk image of the selected device"))
        self.btn_checksum.setToolTip(L.get("MSG_272", "Compute the MD5, SHA1 and SHA256 checksums for the selected image"))
        self.btn_select.setToolTip(L.get("MSG_165", "Click to select or download an image..."))
        self.cmb_boot.setToolTip(L.get("MSG_164", "Method that will be used to make the drive bootable"))
        self.cmb_part_scheme.setToolTip(L.get("MSG_163", "Method that will be used to create partitions"))
        self.cmb_target_sys.setToolTip(L.get("MSG_150", ""))
        self.ed_vol_label.setToolTip(L.get("MSG_159", ""))
        self.cmb_fs.setToolTip(L.get("MSG_157", ""))
        self.cmb_cluster.setToolTip(L.get("MSG_158", ""))
        self.chk_usb_hdd.setToolTip(L.get("MSG_170", ""))
        self.chk_old_bios.setToolTip(L.get("MSG_169", ""))
        self.chk_uefi_val.setToolTip(L.get("MSG_167", ""))
        self.chk_quick.setToolTip(L.get("MSG_162", ""))
        self.chk_ext_label.setToolTip(L.get("MSG_166", ""))
        self.chk_bad_blocks.setToolTip(L.get("MSG_161", ""))
        self.btn_start.setToolTip(L.get("MSG_171", ""))
        self.btn_lang.setToolTip(L.get("MSG_273", "Change the application language"))
        self.btn_about.setToolTip(L.get("MSG_302", "Show information about this application"))
        self.btn_settings.setToolTip(L.get("MSG_301", "Show application settings"))
        self.btn_log.setToolTip(L.get("MSG_303", "Show the log"))
        self.sld_persist.setToolTip(L.get("MSG_125", ""))
        self.cmb_persist_unit.setToolTip(L.get("MSG_126", ""))

        # Bad blocks pass choices
        cur_p = max(0, self.cmb_passes.currentIndex())
        self.cmb_passes.clear()
        self.cmb_passes.addItems([
            L.fmt("MSG_034", 1, default="1 pass"),
            L.fmt("MSG_035", 2, f"({L.fmt('MSG_087', 'SLC')})", default="2 passes (for SLC NAND)"),
            L.fmt("MSG_035", 3, f"({L.fmt('MSG_087', 'MLC')})", default="3 passes (for MLC NAND)"),
            L.fmt("MSG_035", 4, f"({L.fmt('MSG_087', 'TLC')})", default="4 passes (for TLC NAND)"),
        ])
        self.cmb_passes.setCurrentIndex(cur_p)

        # Windows Image option combo
        cur_io = max(0, self.cmb_img_opt.currentIndex())
        self.cmb_img_opt.clear()
        self.cmb_img_opt.addItems([
            L.get("MSG_117", "Standard Windows installation"),
            L.get("MSG_118", "Windows To Go"),
        ])
        self.cmb_img_opt.setCurrentIndex(cur_io)

        self._populate_boot_options(keep_index=True)
        self._populate_target_partitions()
        self._populate_filesystems()
        self._sync_target_system()
        self._update_image_option_visibility()
        if not self._busy:
            self.progress.setFormat(L.get("MSG_210", "READY"))
            n = len(self.devices)
            if n == 1:
                self.sb_left.setText(L.fmt("MSG_208", 1, default="1 device found"))
            else:
                self.sb_left.setText(L.fmt("MSG_209", n, default=f"{n} devices found"))
        self.log_dialog.retranslate()

    def _update_toggle_texts(self) -> None:
        L = self.loc
        d_noun = L.get("MSG_119", "advanced drive properties")
        f_noun = L.get("MSG_120", "advanced format options")
        if self.adv_drive_box.isVisible():
            self.btn_adv_drive.setText("▲ " + L.fmt("MSG_122", d_noun))
        else:
            self.btn_adv_drive.setText("▼ " + L.fmt("MSG_121", d_noun))
        if self.adv_fmt_box.isVisible():
            self.btn_adv_fmt.setText("▲ " + L.fmt("MSG_122", f_noun))
        else:
            self.btn_adv_fmt.setText("▼ " + L.fmt("MSG_121", f_noun))

    # -------------------------------------------------------- Logging & UI state
    def log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_dialog.append_line(f"[{ts}] {msg}")

    def _log_startup_banner(self) -> None:
        self.log("Rufus 4.16.2445 (Linux 1:1 Replica — PySide6)")
        self.log("Reconstructed from rufus-4.16.exe via REA (Reverse Engineer Anything)")
        self.log(f"Host OS: Linux | User: {os.getenv('USER', 'unknown')} | UID: {os.getuid()}")
        self.log("OS root (nobara_root) & /home disks are strictly protected and excluded.")

    def _toggle_adv_drive(self) -> None:
        self.adv_drive_box.setVisible(not self.adv_drive_box.isVisible())
        self._update_toggle_texts()
        self.adjustSize()

    def _toggle_adv_fmt(self) -> None:
        self.adv_fmt_box.setVisible(not self.adv_fmt_box.isVisible())
        self._update_toggle_texts()
        self.adjustSize()

    def _toggle_log(self) -> None:
        if self.log_dialog.isVisible():
            self.log_dialog.hide()
        else:
            geo = self.geometry()
            self.log_dialog.move(geo.right() + 10, geo.top())
            self.log_dialog.show()
            self.log_dialog.raise_()

    def _show_lang_menu(self) -> None:
        menu = QMenu(self)
        for code, name, _ in LANGUAGES:
            act = QAction(name, menu)
            act.setCheckable(True)
            act.setChecked(self.loc.lang == code)
            act.triggered.connect(lambda checked=False, c=code: self._set_language(c))
            menu.addAction(act)
        menu.exec(self.btn_lang.mapToGlobal(self.btn_lang.rect().bottomLeft()))

    def _set_language(self, code: str) -> None:
        self.loc.set_language(code)
        self._retranslate()
        self.log(f"Language switched to {code}")

    def _open_settings(self) -> None:
        dlg = SettingsDialog(
            self.loc,
            self.dry_run,
            self.theme,
            exp_flash_partition=self.exp_flash_partition,
            exp_ask_free_space=self.exp_ask_free_space,
            parent=self,
        )
        if dlg.exec():
            self.dry_run = dlg.dry_run_enabled
            exp_changed = (
                dlg.exp_flash_partition_enabled != self.exp_flash_partition
                or dlg.exp_ask_free_space_enabled != self.exp_ask_free_space
            )
            self.exp_flash_partition = dlg.exp_flash_partition_enabled
            self.exp_ask_free_space = dlg.exp_ask_free_space_enabled
            if exp_changed:
                save_app_settings({
                    "exp_flash_partition": self.exp_flash_partition,
                    "exp_ask_free_space": self.exp_ask_free_space,
                })
                self.log(
                    f"[EXPERIMENTAL] Flash-to-partition={'ON' if self.exp_flash_partition else 'OFF'}, "
                    f"Ask-leave-free-space={'ON' if self.exp_ask_free_space else 'OFF'}"
                )
            self._update_experimental_ui()
            self.log(f"Dry-run mode {'enabled' if self.dry_run else 'disabled'}")
            if dlg.selected_theme != self.theme:
                self.set_theme(dlg.selected_theme, persist=True)

    def _update_mid_badge(self) -> None:
        tags = []
        if self.dry_run:
            tags.append("DRY-RUN")
        if self.exp_flash_partition or self.exp_ask_free_space:
            tags.append("EXP")
        self.sb_mid.setText(" | ".join(tags))

    def _update_experimental_ui(self) -> None:
        self.part_target_container.setVisible(self.exp_flash_partition)
        self._populate_target_partitions()
        self._on_target_part_changed()
        self._update_mid_badge()
        self.adjustSize()

    def _toggle_theme(self) -> None:
        next_theme = "light" if self.theme == "dark" else "dark"
        self.set_theme(next_theme, persist=True)
        self.log(f"Theme switched to {next_theme} mode")

    def set_theme(self, theme: str, persist: bool = True) -> None:
        self.theme = "dark" if theme == "dark" else "light"
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_theme(app, self.theme)
        is_dark = self.theme == "dark"
        self.btn_theme.setIcon(_theme_icon(is_dark))
        self.btn_refresh_dev.setIcon(_refresh_icon(is_dark))
        self.btn_theme.setToolTip(
            "Switch to Light Mode (Ctrl+Alt+T)" if is_dark else "Switch to Dark Mode (Ctrl+Alt+T)"
        )
        if persist:
            save_theme(self.theme)

    def _cheat_usb_hdd(self) -> None:
        self.chk_usb_hdd.setChecked(not self.chk_usb_hdd.isChecked())
        msg = self.loc.fmt(
            "MSG_250" if self.chk_usb_hdd.isChecked() else "MSG_251",
            self.loc.get("MSG_253", "Hard disk detection"),
        )
        self.sb_left.setText(msg)
        self.log(msg)

    def _cheat_binary_units(self) -> None:
        self.binary_units = not self.binary_units
        msg = self.loc.fmt(
            "MSG_250" if self.binary_units else "MSG_251",
            self.loc.get("MSG_263", "Use PROPER size units"),
        )
        self.sb_left.setText(msg)
        self.log(msg)
        self.refresh_devices(force_log=False)

    def _cheat_dry_run(self) -> None:
        self.dry_run = not self.dry_run
        self._update_mid_badge()
        msg = f"Dry-run simulation {'enabled' if self.dry_run else 'disabled'}"
        self.sb_left.setText(msg)
        self.log(msg)

    # -------------------------------------------------------- Device management
    def _poll_devices(self) -> None:
        if not self._busy:
            self.refresh_devices(force_log=False)

    def refresh_devices(self, force_log: bool = False) -> None:
        found = list_usb_devices(list_usb_hdd=self.chk_usb_hdd.isChecked())
        def _sig(devs: List[USBDevice]) -> list:
            return [
                (
                    d.path,
                    d.size_bytes,
                    d.primary_label,
                    tuple((p.path, p.size_bytes, p.label, p.fstype) for p in d.partitions),
                )
                for d in devs
            ]
        old_sig = _sig(self.devices)
        new_sig = _sig(found)
        if not force_log and old_sig == new_sig:
            return

        selected_path = self.selected_device.path if self.selected_device else None
        self.devices = found

        self.cmb_device.blockSignals(True)
        self.cmb_device.clear()
        restore_idx = 0
        for idx, dev in enumerate(self.devices):
            sz = format_size(dev.size_bytes, binary=self.binary_units)
            label = dev.primary_label or " ".join(x for x in [dev.vendor, dev.model] if x).strip() or "USB Drive"
            self.cmb_device.addItem(f"{label} ({dev.path}) [{sz}]", dev)
            if dev.path == selected_path:
                restore_idx = idx
            if force_log or old_sig != new_sig:
                self.log(f"Found USB device: {dev.detailed_description}")
        if self.devices:
            self.cmb_device.setCurrentIndex(restore_idx)
        self.cmb_device.blockSignals(False)

        n = len(self.devices)
        if n == 1:
            self.sb_left.setText(self.loc.fmt("MSG_208", 1, default="1 device found"))
        else:
            self.sb_left.setText(self.loc.fmt("MSG_209", n, default=f"{n} devices found"))

        self._on_device_changed()

    @property
    def selected_device(self) -> Optional[USBDevice]:
        idx = self.cmb_device.currentIndex()
        if 0 <= idx < len(self.devices):
            return self.devices[idx]
        return None

    @property
    def selected_partition(self) -> Optional[PartitionInfo]:
        if not self.exp_flash_partition:
            return None
        data = self.cmb_target_part.currentData()
        return data if isinstance(data, PartitionInfo) else None

    def _populate_target_partitions(self) -> None:
        dev = self.selected_device
        prev_path = self.selected_partition.path if self.selected_partition else None
        self.cmb_target_part.blockSignals(True)
        self.cmb_target_part.clear()
        if dev:
            whole_lbl = (
                f"Toàn bộ USB ({dev.path})"
                if self.loc.lang == "vi-VN"
                else f"Whole USB drive ({dev.path})"
            )
            self.cmb_target_part.addItem(whole_lbl, None)
            restore_idx = 0
            for idx, p in enumerate(dev.partitions, start=1):
                sz = format_size(p.size_bytes, binary=self.binary_units)
                meta = ", ".join(x for x in [p.label or "no label", p.fstype or "raw", sz] if x)
                self.cmb_target_part.addItem(f"{p.path} [{meta}]", p)
                if p.path == prev_path:
                    restore_idx = idx
            self.cmb_target_part.setCurrentIndex(restore_idx)
        else:
            self.cmb_target_part.addItem("(No device)", None)
        self.cmb_target_part.blockSignals(False)

    def _on_target_part_changed(self) -> None:
        part = self.selected_partition
        is_part = part is not None
        is_dd_only = bool(self.current_image and self.current_image.is_dd_only and self.cmb_boot.currentData() == "image")
        self.cmb_part_scheme.setEnabled(not is_part and not is_dd_only and not self._busy)
        self.cmb_target_sys.setEnabled(not is_part and not is_dd_only and not self._busy)
        if is_part and not self.current_image:
            self.ed_vol_label.setText(part.label or "NO_LABEL")
        self._populate_filesystems()
        self._update_image_option_visibility()

    def _on_device_changed(self) -> None:
        dev = self.selected_device
        has_dev = dev is not None
        self.btn_save_img.setEnabled(has_dev and not self._busy)
        self.btn_start.setEnabled((has_dev or self.dry_run) and not self._busy)
        self._populate_target_partitions()
        if dev and not self.current_image:
            self.ed_vol_label.setText(dev.primary_label or "NO_LABEL")
        self._populate_filesystems()
        self._update_persistence_bounds()
        self._on_target_part_changed()

    # -------------------------------------------------------- Boot & ISO options
    def _populate_boot_options(self, keep_index: bool = False) -> None:
        L = self.loc
        prev = self.cmb_boot.currentIndex() if keep_index else 1
        self.cmb_boot.blockSignals(True)
        self.cmb_boot.clear()
        self.cmb_boot.addItem(L.get("MSG_279", "Non bootable"), "non_bootable")
        if self.current_image:
            self.cmb_boot.addItem(self.current_image.filename, "image")
        else:
            self.cmb_boot.addItem(
                L.fmt("MSG_281", L.get("MSG_280", "Disk or ISO image")),
                "image",
            )
        self.cmb_boot.addItem("FreeDOS", "freedos")
        self.cmb_boot.setCurrentIndex(max(0, min(prev, self.cmb_boot.count() - 1)))
        self.cmb_boot.blockSignals(False)

    def _on_boot_changed(self) -> None:
        kind = self.cmb_boot.currentData()
        is_non_boot = kind == "non_bootable"
        self.btn_checksum.setEnabled(bool(self.current_image) and kind == "image" and not self._busy)
        if is_non_boot:
            self.img_opt_container.setVisible(False)
            self.ed_vol_label.setEnabled(True)
            self.cmb_fs.setEnabled(True)
            self.cmb_cluster.setEnabled(True)
            self.cmb_part_scheme.setEnabled(True)
            self.cmb_target_sys.setEnabled(True)
            self.adjustSize()
        else:
            self._update_image_option_visibility()

    def _on_select_image(self) -> None:
        start_dir = str(Path.home() / "Downloads")
        if not os.path.isdir(start_dir):
            start_dir = str(Path.home())
        fname, _ = QFileDialog.getOpenFileName(
            self,
            self.loc.get("MSG_280", "Disk or ISO image"),
            start_dir,
            "Disk & ISO Images (*.iso *.img *.raw *.vhd *.vhdx *.gz *.bz2 *.xz *.zst *.zip);;All Files (*)",
        )
        if not fname:
            return

        self.sb_left.setText(self.loc.get("MSG_202", "Scanning image..."))
        self.log(f"Scanning image: {fname}")
        info = inspect_image(fname)
        self.current_image = info

        self._populate_boot_options()
        self.cmb_boot.setCurrentIndex(1)
        self.btn_checksum.setEnabled(True)
        self.ed_vol_label.setText(info.volume_label or "RUFUS_USB")

        self.log(
            f"Image analysis: {info.boot_type_summary} | Size: {format_size(info.size_bytes, self.binary_units)} | "
            f"EFI={info.is_efi_bootable} BIOS={info.is_bios_bootable} Hybrid={info.is_isohybrid} "
            f"Windows={info.is_windows} >4GB={info.has_4gb_file} Persist={info.has_persistence_support}"
        )
        for n in info.notes:
            self.log(f"  Note: {n}")

        if info.is_truncated:
            QMessageBox.warning(
                self,
                self.loc.get("MSG_297", "Truncated ISO detected"),
                self.loc.fmt("MSG_298", format_size(info.missing_bytes, self.binary_units)),
            )

        # Apply Rufus smart defaults
        if info.is_efi_bootable:
            self.cmb_part_scheme.setCurrentIndex(1)  # GPT
        else:
            self.cmb_part_scheme.setCurrentIndex(0)  # MBR

        self._populate_filesystems()
        if info.is_windows and info.has_4gb_file:
            self._select_fs_by_key("NTFS")
        elif info.is_dd_only:
            self.cmb_fs.setEnabled(False)
            self.cmb_cluster.setEnabled(False)
            self.ed_vol_label.setEnabled(False)
            self.cmb_part_scheme.setEnabled(False)
            self.cmb_target_sys.setEnabled(False)
        else:
            self.cmb_fs.setEnabled(True)
            self.cmb_cluster.setEnabled(True)
            self.ed_vol_label.setEnabled(True)
            self.cmb_part_scheme.setEnabled(True)
            self.cmb_target_sys.setEnabled(True)

        self._update_image_option_visibility()
        self.sb_left.setText(self.loc.fmt("MSG_205", info.filename))

    def _update_image_option_visibility(self) -> None:
        info = self.current_image
        if not info or self.cmb_boot.currentData() != "image":
            self.img_opt_container.setVisible(False)
            self.adjustSize()
            return

        if info.is_windows:
            self.lbl_img_opt.setText(self.loc.get("IDS_IMAGE_OPTION_TXT", "Image option"))
            self.cmb_img_opt.setVisible(True)
            self.persist_widget.setVisible(False)
            self.img_opt_container.setVisible(True)
        elif info.has_persistence_support and self.selected_partition is None:
            self.lbl_img_opt.setText(self.loc.get("MSG_123", "Persistent partition size"))
            self.cmb_img_opt.setVisible(False)
            self.persist_widget.setVisible(True)
            self.img_opt_container.setVisible(True)
            self._update_persistence_bounds()
        else:
            self.img_opt_container.setVisible(False)
        self.adjustSize()

    def _update_persistence_bounds(self) -> None:
        dev = self.selected_device
        img = self.current_image
        if not dev or not img:
            self.sld_persist.setRange(0, 0)
            self.ed_persist.setText(self.loc.get("MSG_124", "No persistence"))
            return
        avail_mb = max(0, (dev.size_bytes - img.size_bytes) // (1024 * 1024) - 512)
        if self.cmb_persist_unit.currentText() == "GB":
            max_val = avail_mb // 1024
        else:
            max_val = avail_mb
        self.sld_persist.setRange(0, max(0, int(max_val)))
        if self.sld_persist.value() == 0:
            self.ed_persist.setText(self.loc.get("MSG_124", "No persistence"))

    def _on_persist_slider(self, val: int) -> None:
        if val <= 0:
            self.ed_persist.setText(self.loc.get("MSG_124", "No persistence"))
        else:
            self.ed_persist.setText(str(val))

    def _on_persist_edit(self) -> None:
        txt = self.ed_persist.text().strip()
        try:
            val = int(txt)
            val = max(0, min(val, self.sld_persist.maximum()))
            self.sld_persist.setValue(val)
        except ValueError:
            self.sld_persist.setValue(0)
            self.ed_persist.setText(self.loc.get("MSG_124", "No persistence"))

    def _on_persist_unit_changed(self) -> None:
        self.sld_persist.setValue(0)
        self._update_persistence_bounds()

    def _get_persistence_mb(self) -> int:
        if not self.persist_widget.isVisible():
            return 0
        val = self.sld_persist.value()
        if val <= 0:
            return 0
        return val * 1024 if self.cmb_persist_unit.currentText() == "GB" else val

    # ------------------------------------------------ Partition / Target / FS
    def _on_part_scheme_changed(self) -> None:
        self._sync_target_system()

    def _sync_target_system(self) -> None:
        L = self.loc
        scheme = self.cmb_part_scheme.currentText()
        self.cmb_target_sys.blockSignals(True)
        self.cmb_target_sys.clear()
        if scheme == "GPT":
            self.cmb_target_sys.addItem(L.get("MSG_032", "UEFI (non CSM)"))
        else:
            if self.chk_old_bios.isChecked():
                self.cmb_target_sys.addItem(L.get("MSG_033", "BIOS or UEFI"))
            self.cmb_target_sys.addItem(L.get("MSG_031", "BIOS (or UEFI-CSM)"))
        self.cmb_target_sys.blockSignals(False)

    def _populate_filesystems(self) -> None:
        L = self.loc
        dev = self.selected_device
        part = self.selected_partition
        target_bytes = part.size_bytes if part else (dev.size_bytes if dev else 0)
        is_large = target_bytes > 32 * 1024 * 1024 * 1024
        fat_label = "Large FAT32" if is_large else "FAT32"
        default_fs = "NTFS" if (self.current_image and self.current_image.is_windows and self.current_image.has_4gb_file) else fat_label

        items = [
            (fat_label, L.fmt("MSG_030", fat_label) if default_fs == fat_label else fat_label),
            ("NTFS", L.fmt("MSG_030", "NTFS") if default_fs == "NTFS" else "NTFS"),
            ("UDF", "UDF"),
            ("exFAT", "exFAT"),
            ("ext4", "ext4"),
        ]
        self.cmb_fs.blockSignals(True)
        self.cmb_fs.clear()
        def_idx = 0
        for idx, (key, disp) in enumerate(items):
            self.cmb_fs.addItem(disp, key)
            if key == default_fs:
                def_idx = idx
        self.cmb_fs.setCurrentIndex(def_idx)
        self.cmb_fs.blockSignals(False)
        self._on_fs_changed()

    def _select_fs_by_key(self, key: str) -> None:
        for i in range(self.cmb_fs.count()):
            if self.cmb_fs.itemData(i) == key:
                self.cmb_fs.setCurrentIndex(i)
                return

    def _on_fs_changed(self) -> None:
        L = self.loc
        fs = self.cmb_fs.currentData() or "FAT32"
        self.cmb_cluster.clear()
        if "FAT32" in fs:
            opts = [
                (0, L.fmt("MSG_030", "16 kilobytes")),
                (4096, "4096 bytes"),
                (8192, "8192 bytes"),
                (16384, "16 kilobytes"),
                (32768, "32 kilobytes"),
                (65536, "64 kilobytes"),
            ]
        elif fs == "NTFS":
            opts = [
                (0, L.fmt("MSG_030", "4096 bytes")),
                (512, "512 bytes"),
                (1024, "1024 bytes"),
                (2048, "2048 bytes"),
                (4096, "4096 bytes"),
                (8192, "8192 bytes"),
                (16384, "16 kilobytes"),
                (32768, "32 kilobytes"),
                (65536, "64 kilobytes"),
            ]
        elif fs == "exFAT":
            opts = [
                (0, L.fmt("MSG_030", "32 kilobytes")),
                (4096, "4096 bytes"),
                (8192, "8192 bytes"),
                (16384, "16 kilobytes"),
                (32768, "32 kilobytes"),
                (65536, "64 kilobytes"),
                (131072, "128 kilobytes"),
            ]
        else:
            opts = [(0, L.fmt("MSG_030", "4096 bytes"))]
        for sz, txt in opts:
            self.cmb_cluster.addItem(txt, sz)

    # -------------------------------------------------------- Actions
    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        for w in (
            self.cmb_device,
            self.cmb_target_part,
            self.btn_refresh_dev,
            self.btn_save_img,
            self.cmb_boot,
            self.btn_checksum,
            self.btn_select,
            self.cmb_img_opt,
            self.sld_persist,
            self.ed_persist,
            self.cmb_persist_unit,
            self.cmb_part_scheme,
            self.cmb_target_sys,
            self.chk_usb_hdd,
            self.chk_old_bios,
            self.chk_uefi_val,
            self.ed_vol_label,
            self.cmb_fs,
            self.cmb_cluster,
            self.chk_quick,
            self.chk_ext_label,
            self.chk_bad_blocks,
            self.cmb_passes,
            self.btn_close,
        ):
            w.setEnabled(not busy)
        if not busy:
            self.btn_checksum.setEnabled(bool(self.current_image) and self.cmb_boot.currentData() == "image")
            self.cmb_passes.setEnabled(self.chk_bad_blocks.isChecked())
            self._on_device_changed()
            self._elapsed_timer.stop()
        else:
            self._start_ts = time.monotonic()
            self.sb_right.setText("00:00:00")
            self._elapsed_timer.start()
        self.btn_start.setEnabled(True)
        self.btn_start.setText(
            self.loc.get("MSG_007", "CANCEL").upper() if busy else self.loc.get("IDC_START", "START").upper()
        )

    def _tick_elapsed(self) -> None:
        sec = int(time.monotonic() - self._start_ts)
        h, rem = divmod(sec, 3600)
        m, s = divmod(rem, 60)
        self.sb_right.setText(f"{h:02d}:{m:02d}:{s:02d}")

    def _set_progress(self, pct: float, text: str, error: bool = False) -> None:
        self.progress.setProperty("state", "error" if error else "ok")
        self.progress.style().unpolish(self.progress)
        self.progress.style().polish(self.progress)
        self.progress.setValue(int(max(0.0, min(100.0, pct)) * 10))
        self.progress.setFormat(text)

    def _on_compute_checksums(self) -> None:
        if not self.current_image or self._busy:
            return
        self._set_busy(True)
        self._set_progress(0.0, self.loc.fmt("MSG_271", "0.0%"))
        self.log(f"Computing MD5/SHA1/SHA256/SHA512 for {self.current_image.path}...")

        self._hash_worker = ChecksumWorker(self.current_image.path)
        self._hash_worker.progress.connect(
            lambda p: self._set_progress(p, self.loc.fmt("MSG_271", f"{p:.1f}%"))
        )
        self._hash_worker.finished_hashes.connect(self._on_hashes_done)
        self._hash_worker.cancelled.connect(self._on_op_cancelled)
        self._hash_worker.failed.connect(self._on_op_failed)
        self._hash_worker.start()

    def _on_hashes_done(self, hashes: Dict[str, str]) -> None:
        self._set_busy(False)
        self._set_progress(100.0, self.loc.get("MSG_210", "READY"))
        for k, v in hashes.items():
            self.log(f"  {k.upper()}: {v}")
        ChecksumsDialog(self.loc, hashes, self).exec()

    def _on_save_disk_image(self) -> None:
        dev = self.selected_device
        if not dev or self._busy:
            return
        fname, _ = QFileDialog.getSaveFileName(
            self,
            self.loc.get("MSG_304", "Create a disk image of the selected device"),
            str(Path.home() / f"{dev.primary_label or dev.name}.img"),
            "Disk Image (*.img);;VHD Image (*.vhd);;All files (*)",
        )
        if not fname:
            return
        job = {
            "mode": "save_image",
            "device": dev.path,
            "output_path": fname,
            "allow_usb_hdd": self.chk_usb_hdd.isChecked(),
        }
        self._launch_worker(job)

    def _on_start_clicked(self) -> None:
        if self._busy:
            reply = QMessageBox.warning(
                self,
                self.loc.get("MSG_049", "Rufus - Cancellation"),
                self.loc.get("MSG_105", "Cancelling may leave the device in an UNUSABLE state.\nAre you sure?"),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply == QMessageBox.Yes:
                self.sb_left.setText(self.loc.get("MSG_201", "Cancelling - Please wait..."))
                if self._flash_worker:
                    self._flash_worker.request_cancel()
                if self._hash_worker:
                    self._hash_worker.request_cancel()
            return

        dev = self.selected_device
        part = self.selected_partition
        if not dev and not self.dry_run:
            QMessageBox.warning(self, "Rufus", self.loc.get("MSG_061", "Please insert a removable media in drive."))
            return

        boot_kind = self.cmb_boot.currentData()
        img = self.current_image
        if boot_kind == "image" and not img:
            QMessageBox.warning(self, "Rufus", self.loc.get("MSG_086", "No image selected"))
            return

        # Check image not on target drive/partition (MSG_358/359)
        if dev and img:
            check_mps = part.mountpoints if part else dev.mountpoints
            for mp in check_mps:
                if mp and os.path.realpath(img.path).startswith(os.path.realpath(mp) + os.sep):
                    QMessageBox.critical(
                        self,
                        self.loc.get("MSG_358", "Unsupported image location"),
                        self.loc.get("MSG_359", "You cannot use an image that is located on the target drive."),
                    )
                    return

        # Image too big check (MSG_088/089)
        target_capacity = part.size_bytes if part else (dev.size_bytes if dev else 0)
        if target_capacity > 0 and img and not img.is_compressed and img.size_bytes > target_capacity:
            QMessageBox.critical(
                self,
                self.loc.get("MSG_088", "Image is too big"),
                self.loc.get("MSG_089", "The image is too big for the selected target."),
            )
            return

        fs = self.cmb_fs.currentData() or "FAT32"
        mode = "format_only"
        autounattend_xml = ""

        if boot_kind == "image" and img:
            if img.is_dd_only:
                mode = "dd_mode"
            elif img.is_windows:
                mode = "iso_mode"
                if img.has_4gb_file and "FAT32" in fs.upper():
                    QMessageBox.warning(
                        self,
                        self.loc.get("MSG_099", "Filesystem limitation"),
                        self.loc.get("MSG_100", "This ISO contains a file larger than 4 GB (incompatible with FAT32)."),
                    )
                    return
                is_wtg = self.cmb_img_opt.currentIndex() == 1
                wue_dlg = WindowsUserExperienceDialog(self.loc, is_wtg=is_wtg, parent=self)
                if not wue_dlg.exec():
                    return
                opts = wue_dlg.get_options()
                if opts.enabled:
                    autounattend_xml = generate_autounattend_xml(opts)
                    self.log("Generated Windows User Experience autounattend.xml customization.")
            elif img.is_isohybrid:
                hyb = IsoHybridDialog(self.loc, self)
                if not hyb.exec():
                    return
                mode = hyb.selected_mode
            else:
                mode = "iso_mode"
        elif boot_kind == "freedos":
            mode = "format_only"

        # EXPERIMENTAL: Ask whether to leave unallocated free space (whole USB in ISO/format mode)
        leave_free_space_mb = 0
        if self.exp_ask_free_space and part is None and mode in {"iso_mode", "format_only"}:
            total_mb = (dev.size_bytes // (1024 * 1024)) if dev else 32768
            img_mb = (img.size_bytes // (1024 * 1024)) if (boot_kind == "image" and img) else 0
            min_req_mb = img_mb + self._get_persistence_mb() + 256
            fs_dlg = LeaveFreeSpaceDialog(self.loc, total_mb=total_mb, min_required_mb=min_req_mb, parent=self)
            if not fs_dlg.exec():
                return
            leave_free_space_mb = fs_dlg.leave_free_space_mb
            if leave_free_space_mb > 0:
                self.log(f"[EXPERIMENTAL] User chose to leave {leave_free_space_mb} MiB unallocated free space.")

        # Multiple partitions warning (MSG_093/094) — only when erasing the whole disk
        if dev and part is None and len(dev.partitions) > 1:
            ans = QMessageBox.warning(
                self,
                self.loc.get("MSG_094", "Multiple partitions detected"),
                self.loc.get("MSG_093", "IMPORTANT: THIS DRIVE CONTAINS MULTIPLE PARTITIONS!!"),
                QMessageBox.Ok | QMessageBox.Cancel,
                QMessageBox.Cancel,
            )
            if ans != QMessageBox.Ok:
                return

        # Mandatory Rufus Data Destruction Warning (MSG_003)
        if part is not None:
            dev_label = f"PARTITION {part.path} [{part.label or 'no label'}, {format_size(part.size_bytes, self.binary_units)}]"
            warn_text = (
                self.loc.fmt("MSG_003", dev_label)
                + "\n\n(Experimental partition-only mode: other partitions on this USB drive will be preserved.)"
            )
        else:
            dev_label = dev.display_name if dev else "[DRY-RUN VIRTUAL USB]"
            warn_text = self.loc.fmt("MSG_003", dev_label)
            if leave_free_space_mb > 0:
                warn_text += f"\n\n(Experimental: ~{leave_free_space_mb / 1024:.2f} GB unallocated free space will be reserved at the end of the drive.)"
        if self.dry_run:
            warn_text = "[DRY-RUN MODE — NO DATA WILL BE WRITTEN]\n\n" + warn_text
        confirm = QMessageBox.warning(
            self,
            "Rufus",
            warn_text,
            QMessageBox.Ok | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )
        if confirm != QMessageBox.Ok:
            return

        job = {
            "mode": mode,
            "device": dev.path if dev else "/dev/sdz",
            "target_partition": part.path if part else "",
            "image_path": img.path if (boot_kind == "image" and img) else "",
            "partition_scheme": self.cmb_part_scheme.currentText(),
            "file_system": fs,
            "cluster_bytes": int(self.cmb_cluster.currentData() or 0),
            "volume_label": self.ed_vol_label.text().strip() or "RUFUS_USB",
            "quick_format": self.chk_quick.isChecked(),
            "extended_label": self.chk_ext_label.isChecked(),
            "bad_blocks": self.chk_bad_blocks.isChecked(),
            "bad_blocks_passes": self.cmb_passes.currentIndex() + 1,
            "persistence_mb": 0 if part else self._get_persistence_mb(),
            "leave_free_space_mb": leave_free_space_mb,
            "allow_usb_hdd": self.chk_usb_hdd.isChecked(),
            "autounattend_xml": autounattend_xml,
        }
        self._launch_worker(job)

    def _launch_worker(self, job: Dict[str, object]) -> None:
        self._set_busy(True)
        self._set_progress(1.0, self.loc.get("MSG_225", "Requesting disk access..."))
        self._flash_worker = FlashWorker(job, dry_run=self.dry_run)
        self._flash_worker.log_line.connect(self.log)
        self._flash_worker.progress.connect(self._on_worker_progress)
        self._flash_worker.succeeded.connect(self._on_op_succeeded)
        self._flash_worker.failed.connect(self._on_op_failed)
        self._flash_worker.cancelled.connect(self._on_op_cancelled)
        self._flash_worker.start()

    def _on_worker_progress(self, pct: float, status: str) -> None:
        self._set_progress(pct, status)
        self.sb_left.setText(status)

    def _on_op_succeeded(self, msg: str) -> None:
        self._set_busy(False)
        self._set_progress(100.0, self.loc.get("MSG_210", "READY"))
        self.sb_left.setText(self.loc.get("MSG_050", "Success."))
        self.log(f"DONE: {msg}")
        self.refresh_devices(force_log=False)

    def _on_op_cancelled(self) -> None:
        self._set_busy(False)
        self._set_progress(0.0, self.loc.get("MSG_211", "Cancelled"), error=True)
        self.sb_left.setText(self.loc.get("MSG_041", "Operation cancelled by the user"))
        self.log("Operation cancelled by user.")

    def _on_op_failed(self, err: str) -> None:
        self._set_busy(False)
        self._set_progress(100.0, self.loc.get("MSG_212", "Failed"), error=True)
        self.sb_left.setText(self.loc.fmt("MSG_043", err[:60]))
        self.log(f"FAILED: {err}")
        QMessageBox.critical(self, self.loc.get("MSG_042", "Error"), err)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self._busy:
            reply = QMessageBox.warning(
                self,
                self.loc.get("MSG_049", "Rufus - Cancellation"),
                self.loc.get("MSG_105", "Cancelling may leave the device in an UNUSABLE state.\nAre you sure?"),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                event.ignore()
                return
            if self._flash_worker and self._flash_worker.isRunning():
                self._flash_worker.request_cancel()
                self._flash_worker.wait(5000)
            if self._hash_worker and self._hash_worker.isRunning():
                self._hash_worker.request_cancel()
                self._hash_worker.wait(5000)
        self.log_dialog.close()
        event.accept()
