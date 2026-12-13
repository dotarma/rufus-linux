"""1:1 Replicas of Rufus 4.16.2445 secondary dialogs (extracted from PE DLGTEMPLATEEX)."""

from __future__ import annotations

import getpass
from pathlib import Path
from typing import Dict, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QSlider,
    QSpinBox,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from core.loc import Localizer
from core.wue_generator import WUEOptions

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

GPLV3_SUMMARY = """GNU GENERAL PUBLIC LICENSE
Version 3, 29 June 2007

Rufus - The Reliable USB Formatting Utility
Original Windows utility Copyright © 2011-2026 Pete Batard <pete@akeo.ie>

This Linux 1:1 Python/PySide6 replica was reconstructed from the UI dialog
templates, localization tables, and feature structure of rufus-4.16.exe
(SHA-256: 8351a56c134aa6dd26a930d702cc3fd57f11ef90b17e55a8de960d5a73d46cfc)
analyzed using REA (Reverse Engineer Anything).

This program is free software: you can redistribute it and/or modify it
under the terms of the GNU General Public License as published by the Free
Software Foundation, either version 3 of the License, or (at your option)
any later version.

This program is distributed in the hope that it will be useful, but WITHOUT
ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for
more details: https://www.gnu.org/licenses/gpl-3.0.en.html
"""


def _app_icon() -> QIcon:
    p = ASSETS_DIR / "rufus_icon.png"
    return QIcon(str(p)) if p.exists() else QIcon()


class ChecksumsDialog(QDialog):
    """Replica of IDD_CHECKSUM (MD5, SHA1, SHA256, SHA512)."""

    def __init__(self, loc: Localizer, hashes: Dict[str, str], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Checksums")
        self.setWindowIcon(_app_icon())
        self.setFixedWidth(520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(8)

        mono = QFont("Monospace", 9)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        form.setSpacing(8)

        for label, key, multiline in [
            ("MD5:", "md5", False),
            ("SHA1:", "sha1", False),
            ("SHA256:", "sha256", True),
            ("SHA512:", "sha512", True),
        ]:
            val = hashes.get(key, "")
            if multiline:
                ed = QPlainTextEdit(val)
                ed.setObjectName("MonoView")
                ed.setReadOnly(True)
                ed.setFont(mono)
                ed.setFixedHeight(44 if key == "sha256" else 68)
            else:
                ed = QLineEdit(val)
                ed.setObjectName("MonoView")
                ed.setReadOnly(True)
                ed.setFont(mono)
            form.addRow(QLabel(label), ed)

        layout.addLayout(form)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        ok_btn = QPushButton(loc.get("IDOK", "OK"))
        ok_btn.setFixedWidth(84)
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self.accept)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)


class LogDialog(QDialog):
    """Replica of IDD_LOG (non-modal live log window with Clear, Save, Close)."""

    def __init__(self, loc: Localizer, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.loc = loc
        self.setWindowTitle(loc.get("IDD_LOG", "Log"))
        self.setWindowIcon(_app_icon())
        self.resize(560, 520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 10)
        layout.setSpacing(8)

        self.text = QPlainTextEdit()
        self.text.setObjectName("MonoView")
        self.text.setReadOnly(True)
        self.text.setFont(QFont("Monospace", 9))
        layout.addWidget(self.text)

        row = QHBoxLayout()
        row.addStretch()
        self.btn_clear = QPushButton(loc.get("IDC_LOG_CLEAR", "Clear"))
        self.btn_save = QPushButton(loc.get("IDC_LOG_SAVE", "Save"))
        self.btn_close = QPushButton(loc.get("IDCANCEL", "Close"))
        for b in (self.btn_clear, self.btn_save, self.btn_close):
            b.setFixedWidth(84)
            row.addWidget(b)
        layout.addLayout(row)

        self.btn_clear.clicked.connect(self.text.clear)
        self.btn_save.clicked.connect(self._save_log)
        self.btn_close.clicked.connect(self.hide)

    def append_line(self, line: str) -> None:
        self.text.appendPlainText(line)

    def retranslate(self) -> None:
        self.setWindowTitle(self.loc.get("IDD_LOG", "Log"))
        self.btn_clear.setText(self.loc.get("IDC_LOG_CLEAR", "Clear"))
        self.btn_save.setText(self.loc.get("IDC_LOG_SAVE", "Save"))
        self.btn_close.setText(self.loc.get("IDCANCEL", "Close"))

    def _save_log(self) -> None:
        fname, _ = QFileDialog.getSaveFileName(
            self,
            self.loc.get("MSG_108", "Rufus log"),
            str(Path.home() / "rufus.log"),
            "Log files (*.log *.txt);;All files (*)",
        )
        if fname:
            Path(fname).write_text(self.text.toPlainText(), encoding="utf-8")


class LicenseDialog(QDialog):
    """Replica of IDD_LICENSE."""

    def __init__(self, loc: Localizer, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(loc.get("IDD_LICENSE", "Rufus License"))
        self.setWindowIcon(_app_icon())
        self.resize(520, 340)

        layout = QVBoxLayout(self)
        ed = QPlainTextEdit(GPLV3_SUMMARY)
        ed.setObjectName("MonoView")
        ed.setReadOnly(True)
        ed.setFont(QFont("Monospace", 9))
        layout.addWidget(ed)

        row = QHBoxLayout()
        row.addStretch()
        btn = QPushButton(loc.get("IDCANCEL", "Close"))
        btn.setFixedWidth(84)
        btn.clicked.connect(self.accept)
        row.addWidget(btn)
        layout.addLayout(row)


class AboutDialog(QDialog):
    """Replica of IDD_ABOUTBOX."""

    def __init__(self, loc: Localizer, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.loc = loc
        self.setWindowTitle(loc.get("IDD_ABOUTBOX", "About Rufus"))
        self.setWindowIcon(_app_icon())
        self.setFixedSize(490, 355)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 12)
        outer.setSpacing(10)

        top = QHBoxLayout()
        icon_lbl = QLabel()
        pm = QPixmap(str(ASSETS_DIR / "rufus_icon.png"))
        if not pm.isNull():
            icon_lbl.setPixmap(pm.scaled(48, 48, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        icon_lbl.setAlignment(Qt.AlignTop)
        top.addWidget(icon_lbl)

        info_box = QTextBrowser()
        info_box.setOpenExternalLinks(True)
        info_box.setHtml(
            f"<b>{loc.get('MSG_174', 'Rufus - The Reliable USB Formatting Utility')}</b><br>"
            f"Version 4.16 (Build 2445) — <i>Linux 1:1 Python/PySide6 Replica</i><br><br>"
            "Reconstructed directly from <code>rufus-4.16.exe</code> Win32 dialog templates, "
            "embedded localization tables (<code>en-US</code> / <code>vi-VN</code>), and PE resources "
            "via <b>REA (Reverse Engineer Anything)</b>.<br><br>"
            "Native Linux backend: <code>lsblk</code>, <code>parted</code>, <code>wipefs</code>, "
            "<code>mkfs.*</code>, <code>7z</code>, <code>badblocks</code>, <code>pkexec</code>."
        )
        info_box.setFixedHeight(165)
        top.addWidget(info_box, 1)
        outer.addLayout(top)

        credits = QPlainTextEdit(
            "Additional Copyrights & Credits:\n"
            "• Original Rufus design & localization: Pete Batard (GPLv3)\n"
            "• Binary structure evidence: REA v7.1.0\n"
            "• UI framework: PySide6 (Qt 6)\n"
            "• Target SHA-256: 8351a56c134aa6dd26a930d702cc3fd57f11ef90b17e55a8de960d5a73d46cfc"
        )
        credits.setReadOnly(True)
        credits.setFixedHeight(96)
        outer.addWidget(credits)

        btn_row = QHBoxLayout()
        lic_btn = QPushButton(loc.get("IDC_ABOUT_LICENSE", "License"))
        lic_btn.setFixedWidth(84)
        lic_btn.clicked.connect(lambda: LicenseDialog(self.loc, self).exec())
        btn_row.addWidget(lic_btn)
        btn_row.addStretch()
        ok_btn = QPushButton(loc.get("IDOK", "OK"))
        ok_btn.setFixedWidth(84)
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self.accept)
        btn_row.addWidget(ok_btn)
        outer.addLayout(btn_row)


class SettingsDialog(QDialog):
    """Replica of IDD_UPDATE_POLICY + Theme + EXPERIMENTAL SETTINGS."""

    def __init__(
        self,
        loc: Localizer,
        dry_run: bool,
        theme: str = "light",
        exp_flash_partition: bool = False,
        exp_ask_free_space: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.loc = loc
        self.setWindowTitle(loc.get("IDD_UPDATE_POLICY", "Update policy and settings"))
        self.setWindowIcon(_app_icon())
        self.setFixedWidth(500)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 12)
        outer.setSpacing(10)

        top = QHBoxLayout()
        icon_lbl = QLabel()
        pm = QPixmap(str(ASSETS_DIR / "rufus_icon.png"))
        if not pm.isNull():
            icon_lbl.setPixmap(pm.scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        icon_lbl.setAlignment(Qt.AlignTop)
        top.addWidget(icon_lbl)

        policy = QPlainTextEdit(
            f"{loc.get('MSG_179', 'Update Policy:')}\n"
            f"{loc.get('MSG_180', '')}\n"
            f"• {loc.get('MSG_181', '')}\n"
            f"• {loc.get('MSG_182', '')}\n"
            f"• {loc.get('MSG_183', '')}\n\n"
            f"{loc.get('MSG_185', 'Update Process:')}\n"
            "Local Linux replica does not run background services or contact external update servers."
        )
        policy.setReadOnly(True)
        policy.setFixedHeight(115)
        top.addWidget(policy, 1)
        outer.addLayout(top)

        bottom = QHBoxLayout()
        grp = QGroupBox(loc.get("IDS_UPDATE_SETTINGS_GRP", "Settings"))
        form = QFormLayout(grp)
        self.cmb_freq = QComboBox()
        self.cmb_freq.addItems([
            loc.get("MSG_013", "Disabled"),
            loc.get("MSG_014", "Daily"),
            loc.get("MSG_015", "Weekly"),
            loc.get("MSG_016", "Monthly"),
        ])
        self.cmb_beta = QComboBox()
        self.cmb_beta.addItems([loc.get("MSG_009", "No"), loc.get("MSG_008", "Yes")])
        self.cmb_theme = QComboBox()
        self.cmb_theme.addItem("Light", "light")
        self.cmb_theme.addItem("Dark", "dark")
        self.cmb_theme.setCurrentIndex(1 if theme == "dark" else 0)
        self.chk_dry_run = QCheckBox("Safe Dry-Run mode (simulate without writing)")
        self.chk_dry_run.setChecked(dry_run)
        form.addRow(loc.get("IDS_UPDATE_FREQUENCY_TXT", "Check for updates"), self.cmb_freq)
        form.addRow(loc.get("IDS_INCLUDE_BETAS_TXT", "Include beta versions"), self.cmb_beta)
        form.addRow("Appearance / Theme", self.cmb_theme)
        form.addRow(self.chk_dry_run)
        bottom.addWidget(grp, 1)

        right_btns = QVBoxLayout()
        right_btns.addSpacing(12)
        btn_check = QPushButton(loc.get("IDC_CHECK_NOW", "Check Now"))
        btn_check.setFixedWidth(92)
        btn_check.clicked.connect(
            lambda: QMessageBox.information(
                self,
                "Rufus",
                loc.get("MSG_247", "No new version of Rufus was found"),
            )
        )
        btn_close = QPushButton(loc.get("IDCANCEL", "Close"))
        btn_close.setFixedWidth(92)
        btn_close.setDefault(True)
        btn_close.clicked.connect(self.accept)
        right_btns.addWidget(btn_check)
        right_btns.addWidget(btn_close)
        right_btns.addStretch()
        bottom.addLayout(right_btns)

        outer.addLayout(bottom)

        # ==================== EXPERIMENTAL SETTINGS ====================
        exp_grp = QGroupBox("EXPERIMENTAL SETTINGS")
        exp_grp.setObjectName("ExperimentalGroup")
        exp_v = QVBoxLayout(exp_grp)
        exp_v.setSpacing(6)
        exp_note = QLabel(
            "Enable experimental Linux flashing features below (disabled by default):"
        )
        exp_note.setWordWrap(True)
        exp_v.addWidget(exp_note)

        self.chk_exp_partition = QCheckBox(
            "Flash to a specific partition instead of the whole USB drive"
        )
        self.chk_exp_partition.setChecked(exp_flash_partition)
        self.chk_exp_partition.setToolTip(
            "Shows a Target partition selector under Device so you can format/flash a single "
            "existing USB partition (e.g. /dev/sda2) without touching the partition table or other partitions."
        )
        exp_v.addWidget(self.chk_exp_partition)

        self.chk_exp_free_space = QCheckBox(
            "Ask whether to leave unallocated free space before flashing"
        )
        self.chk_exp_free_space.setChecked(exp_ask_free_space)
        self.chk_exp_free_space.setToolTip(
            "Prompts on START to optionally reserve unallocated free space at the end of the USB drive "
            "(for creating extra data partitions later)."
        )
        exp_v.addWidget(self.chk_exp_free_space)

        outer.addWidget(exp_grp)
        self.adjustSize()

    @property
    def dry_run_enabled(self) -> bool:
        return self.chk_dry_run.isChecked()

    @property
    def selected_theme(self) -> str:
        return str(self.cmb_theme.currentData() or "light")

    @property
    def exp_flash_partition_enabled(self) -> bool:
        return self.chk_exp_partition.isChecked()

    @property
    def exp_ask_free_space_enabled(self) -> bool:
        return self.chk_exp_free_space.isChecked()


class WindowsUserExperienceDialog(QDialog):
    """Replica of Rufus 4.16 Windows User Experience dialog (MSG_327..MSG_335, MSG_324)."""

    def __init__(
        self,
        loc: Localizer,
        is_wtg: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(loc.get("MSG_327", "Windows User Experience"))
        self.setWindowIcon(_app_icon())
        self.setFixedWidth(500)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(8)

        hdr = QHBoxLayout()
        icon_lbl = QLabel()
        pm = QPixmap(str(ASSETS_DIR / "rufus_icon.png"))
        if not pm.isNull():
            icon_lbl.setPixmap(pm.scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        hdr.addWidget(icon_lbl)
        title = QLabel(f"<b>{loc.get('MSG_328', 'Customize Windows installation?')}</b>")
        hdr.addWidget(title, 1)
        layout.addLayout(hdr)

        self.chk_tpm = QCheckBox(loc.get("MSG_329", "Remove requirement for 4GB+ RAM, Secure Boot and TPM 2.0"))
        self.chk_tpm.setChecked(True)
        self.chk_tpm.setToolTip(loc.get("MSG_360", ""))
        layout.addWidget(self.chk_tpm)

        self.chk_msa = QCheckBox(loc.get("MSG_330", "Remove requirement for an online Microsoft account"))
        self.chk_msa.setChecked(True)
        self.chk_msa.setToolTip(loc.get("MSG_361", ""))
        layout.addWidget(self.chk_msa)

        user_row = QHBoxLayout()
        self.chk_local = QCheckBox(loc.get("MSG_333", "Create a local account with username:"))
        self.chk_local.setToolTip(loc.get("MSG_364", ""))
        self.ed_user = QLineEdit(getpass.getuser())
        self.ed_user.setEnabled(False)
        self.chk_local.toggled.connect(self.ed_user.setEnabled)
        user_row.addWidget(self.chk_local)
        user_row.addWidget(self.ed_user, 1)
        layout.addLayout(user_row)

        self.chk_reg = QCheckBox(loc.get("MSG_334", "Set regional options to the same values as this user's"))
        self.chk_reg.setToolTip(loc.get("MSG_365", ""))
        layout.addWidget(self.chk_reg)

        self.chk_privacy = QCheckBox(loc.get("MSG_331", "Disable data collection (Skip privacy questions)"))
        self.chk_privacy.setChecked(True)
        self.chk_privacy.setToolTip(loc.get("MSG_362", ""))
        layout.addWidget(self.chk_privacy)

        self.chk_bitlocker = QCheckBox(loc.get("MSG_335", "Disable BitLocker automatic device encryption"))
        self.chk_bitlocker.setChecked(True)
        self.chk_bitlocker.setToolTip(loc.get("MSG_366", ""))
        layout.addWidget(self.chk_bitlocker)

        self.chk_wtg_disks = QCheckBox(loc.get("MSG_332", "Prevent Windows To Go from accessing internal disks"))
        self.chk_wtg_disks.setChecked(is_wtg)
        self.chk_wtg_disks.setVisible(is_wtg)
        self.chk_wtg_disks.setToolTip(loc.get("MSG_363", ""))
        layout.addWidget(self.chk_wtg_disks)

        self.chk_qol = QCheckBox(
            loc.get("MSG_324", "QoL improvements (Don't force Copilot, OneDrive, Outlook, Fast Startup, etc.)")
        )
        self.chk_qol.setToolTip(loc.get("MSG_370", ""))
        layout.addWidget(self.chk_qol)

        btns = QHBoxLayout()
        btns.addStretch()
        ok_btn = QPushButton(loc.get("IDOK", "OK"))
        cancel_btn = QPushButton(loc.get("MSG_007", "Cancel"))
        ok_btn.setFixedWidth(84)
        cancel_btn.setFixedWidth(84)
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self.accept)
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(ok_btn)
        btns.addWidget(cancel_btn)
        layout.addLayout(btns)

    def get_options(self) -> WUEOptions:
        return WUEOptions(
            bypass_tpm_ram_sb=self.chk_tpm.isChecked(),
            bypass_msa=self.chk_msa.isChecked(),
            create_local_user=self.chk_local.isChecked(),
            local_username=self.ed_user.text().strip(),
            set_regional=self.chk_reg.isChecked(),
            disable_data_collection=self.chk_privacy.isChecked(),
            disable_bitlocker=self.chk_bitlocker.isChecked(),
            disable_wtg_internal_disks=self.chk_wtg_disks.isChecked(),
            qol_improvements=self.chk_qol.isChecked(),
            enabled=any([
                self.chk_tpm.isChecked(),
                self.chk_msa.isChecked(),
                self.chk_local.isChecked(),
                self.chk_reg.isChecked(),
                self.chk_privacy.isChecked(),
                self.chk_bitlocker.isChecked(),
                self.chk_wtg_disks.isChecked(),
                self.chk_qol.isChecked(),
            ]),
        )


class IsoHybridDialog(QDialog):
    """Replica of Rufus ISOHybrid Mode Selection dialog (MSG_274..MSG_277)."""

    def __init__(self, loc: Localizer, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        iso_str = loc.get("MSG_036", "ISO Image")
        dd_str = loc.get("MSG_095", "DD Image")
        self.setWindowTitle(loc.fmt("MSG_274", "ISOHybrid", default="ISOHybrid image detected"))
        self.setWindowIcon(_app_icon())
        self.setFixedWidth(520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(10)

        top = QHBoxLayout()
        icon_lbl = QLabel()
        pm = QPixmap(str(ASSETS_DIR / "rufus_icon.png"))
        if not pm.isNull():
            icon_lbl.setPixmap(pm.scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        icon_lbl.setAlignment(Qt.AlignTop)
        top.addWidget(icon_lbl)

        msg = QLabel(loc.fmt("MSG_275", iso_str, dd_str, iso_str, dd_str))
        msg.setWordWrap(True)
        top.addWidget(msg, 1)
        layout.addLayout(top)

        self.rb_iso = QRadioButton(loc.fmt("MSG_276", iso_str))
        self.rb_dd = QRadioButton(loc.fmt("MSG_277", dd_str))
        self.rb_iso.setChecked(True)
        layout.addWidget(self.rb_iso)
        layout.addWidget(self.rb_dd)

        btns = QHBoxLayout()
        btns.addStretch()
        ok_btn = QPushButton(loc.get("IDOK", "OK"))
        cancel_btn = QPushButton(loc.get("MSG_007", "Cancel"))
        ok_btn.setFixedWidth(84)
        cancel_btn.setFixedWidth(84)
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self.accept)
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(ok_btn)
        btns.addWidget(cancel_btn)
        layout.addLayout(btns)

    @property
    def selected_mode(self) -> str:
        return "dd_mode" if self.rb_dd.isChecked() else "iso_mode"


class LeaveFreeSpaceDialog(QDialog):
    """Experimental prompt asking whether to leave unallocated free space at the end of USB."""

    def __init__(
        self,
        loc: Localizer,
        total_mb: int,
        min_required_mb: int,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.loc = loc
        self.total_mb = max(512, total_mb)
        self.min_required_mb = max(256, min_required_mb)
        self.max_free_mb = max(0, self.total_mb - self.min_required_mb)

        is_vi = loc.lang == "vi-VN"
        self.setWindowTitle(
            "Để lại khoảng trống trên USB? (Experimental)"
            if is_vi
            else "Leave Unallocated Free Space? (Experimental)"
        )
        self.setWindowIcon(_app_icon())
        self.setFixedWidth(520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(10)

        top = QHBoxLayout()
        icon_lbl = QLabel()
        pm = QPixmap(str(ASSETS_DIR / "rufus_icon.png"))
        if not pm.isNull():
            icon_lbl.setPixmap(pm.scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        icon_lbl.setAlignment(Qt.AlignTop)
        top.addWidget(icon_lbl)

        desc = QLabel(
            "Bạn có muốn để lại một phần dung lượng trống (unallocated) ở cuối USB sau khi flash không?"
            if is_vi
            else "Do you want to leave unallocated free space at the end of the USB drive after flashing?"
        )
        desc.setWordWrap(True)
        top.addWidget(desc, 1)
        layout.addLayout(top)

        self.rb_full = QRadioButton(
            "Dùng toàn bộ dung lượng USB (mặc định)"
            if is_vi
            else "Use entire USB drive (default)"
        )
        self.rb_leave = QRadioButton(
            "Để lại khoảng trống (unallocated) ở cuối USB:"
            if is_vi
            else "Leave unallocated free space at end of USB:"
        )
        self.rb_full.setChecked(True)
        layout.addWidget(self.rb_full)
        layout.addWidget(self.rb_leave)

        # Controls row: slider + spinbox + unit
        ctrl_row = QHBoxLayout()
        ctrl_row.setContentsMargins(20, 0, 0, 0)
        ctrl_row.setSpacing(8)
        self.slider = QSlider(Qt.Horizontal)
        self.spin = QSpinBox()
        self.spin.setFixedWidth(84)
        self.cmb_unit = QComboBox()
        self.cmb_unit.addItems(["GB", "MB"])
        self.cmb_unit.setFixedWidth(60)
        ctrl_row.addWidget(self.slider, 1)
        ctrl_row.addWidget(self.spin)
        ctrl_row.addWidget(self.cmb_unit)
        layout.addLayout(ctrl_row)

        self.lbl_summary = QLabel("")
        self.lbl_summary.setWordWrap(True)
        self.lbl_summary.setContentsMargins(20, 0, 0, 0)
        layout.addWidget(self.lbl_summary)

        btns = QHBoxLayout()
        btns.addStretch()
        ok_btn = QPushButton(loc.get("IDOK", "OK"))
        cancel_btn = QPushButton(loc.get("MSG_007", "Cancel"))
        ok_btn.setFixedWidth(84)
        cancel_btn.setFixedWidth(84)
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self.accept)
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(ok_btn)
        btns.addWidget(cancel_btn)
        layout.addLayout(btns)

        self.rb_leave.toggled.connect(self._sync_enabled)
        self.cmb_unit.currentIndexChanged.connect(self._rebuild_range)
        self.slider.valueChanged.connect(self._on_slider)
        self.spin.valueChanged.connect(self._on_spin)

        if self.max_free_mb < 128:
            self.rb_leave.setEnabled(False)
        self._rebuild_range()
        self._sync_enabled()

    def _sync_enabled(self) -> None:
        on = self.rb_leave.isChecked() and self.max_free_mb >= 128
        self.slider.setEnabled(on)
        self.spin.setEnabled(on)
        self.cmb_unit.setEnabled(on)
        self._update_summary()

    def _rebuild_range(self) -> None:
        is_gb = self.cmb_unit.currentText() == "GB"
        max_u = (self.max_free_mb // 1024) if is_gb else self.max_free_mb
        if is_gb and max_u < 1:
            self.cmb_unit.blockSignals(True)
            self.cmb_unit.setCurrentText("MB")
            self.cmb_unit.blockSignals(False)
            is_gb = False
            max_u = self.max_free_mb
        self.slider.blockSignals(True)
        self.spin.blockSignals(True)
        self.slider.setRange(0, max(0, int(max_u)))
        self.spin.setRange(0, max(0, int(max_u)))
        default_val = max(1, int(max_u // 2)) if max_u > 0 else 0
        self.slider.setValue(default_val)
        self.spin.setValue(default_val)
        self.slider.blockSignals(False)
        self.spin.blockSignals(False)
        self._update_summary()

    def _on_slider(self, v: int) -> None:
        self.spin.blockSignals(True)
        self.spin.setValue(v)
        self.spin.blockSignals(False)
        self._update_summary()

    def _on_spin(self, v: int) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(v)
        self.slider.blockSignals(False)
        self._update_summary()

    def _update_summary(self) -> None:
        free_mb = self.leave_free_space_mb
        used_mb = max(0, self.total_mb - free_mb)
        if self.loc.lang == "vi-VN":
            self.lbl_summary.setText(
                f"Phân vùng flash: <b>{used_mb / 1024:.2f} GB</b> | "
                f"Khoảng trống giữ lại: <b>{free_mb / 1024:.2f} GB</b> "
                f"(Tổng: {self.total_mb / 1024:.2f} GB)"
            )
        else:
            self.lbl_summary.setText(
                f"Flash partition: <b>{used_mb / 1024:.2f} GB</b> | "
                f"Unallocated free space: <b>{free_mb / 1024:.2f} GB</b> "
                f"(Total: {self.total_mb / 1024:.2f} GB)"
            )

    @property
    def leave_free_space_mb(self) -> int:
        if not self.rb_leave.isChecked():
            return 0
        val = self.spin.value()
        if val <= 0:
            return 0
        mb = val * 1024 if self.cmb_unit.currentText() == "GB" else val
        return min(mb, self.max_free_mb)
