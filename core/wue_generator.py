"""Rufus 4.16 Windows User Experience (autounattend.xml) generator."""

from __future__ import annotations

from dataclasses import dataclass
from xml.sax.saxutils import escape


@dataclass
class WUEOptions:
    bypass_tpm_ram_sb: bool = True
    bypass_msa: bool = True
    create_local_user: bool = False
    local_username: str = ""
    set_regional: bool = False
    disable_data_collection: bool = True
    disable_bitlocker: bool = True
    disable_wtg_internal_disks: bool = False
    qol_improvements: bool = False
    enabled: bool = False


def generate_autounattend_xml(opts: WUEOptions) -> str:
    """Generate a Rufus-compatible Windows autounattend.xml payload."""
    pe_cmds: list[str] = []
    spec_cmds: list[str] = []
    oobe_cmds: list[str] = []

    if opts.bypass_tpm_ram_sb:
        pe_cmds.extend([
            r'reg add "HKLM\SYSTEM\Setup\LabConfig" /v BypassTPMCheck /t REG_DWORD /d 1 /f',
            r'reg add "HKLM\SYSTEM\Setup\LabConfig" /v BypassSecureBootCheck /t REG_DWORD /d 1 /f',
            r'reg add "HKLM\SYSTEM\Setup\LabConfig" /v BypassRAMCheck /t REG_DWORD /d 1 /f',
            r'reg add "HKLM\SYSTEM\Setup\LabConfig" /v BypassStorageCheck /t REG_DWORD /d 1 /f',
            r'reg add "HKLM\SYSTEM\Setup\LabConfig" /v BypassCPUCheck /t REG_DWORD /d 1 /f',
        ])

    if opts.bypass_msa:
        spec_cmds.append(
            r'reg add "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\OOBE" /v BypassNRO /t REG_DWORD /d 1 /f'
        )

    if opts.disable_bitlocker:
        spec_cmds.append(
            r'reg add "HKLM\SYSTEM\CurrentControlSet\Control\BitLocker" /v PreventDeviceEncryption /t REG_DWORD /d 1 /f'
        )

    if opts.disable_wtg_internal_disks:
        spec_cmds.append(
            r'reg add "HKLM\SYSTEM\CurrentControlSet\Services\partmgr\Parameters" /v SanPolicy /t REG_DWORD /d 4 /f'
        )

    if opts.qol_improvements:
        oobe_cmds.extend([
            r'reg add "HKCU\Software\Policies\Microsoft\Windows\WindowsCopilot" /v TurnOffWindowsCopilot /t REG_DWORD /d 1 /f',
            r'reg add "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Power" /v HiberbootEnabled /t REG_DWORD /d 0 /f',
        ])

    def _run_sync(cmds: list[str]) -> str:
        if not cmds:
            return ""
        blocks = []
        for idx, cmd in enumerate(cmds, 1):
            blocks.append(
                f"        <RunSynchronousCommand wcm:action=\"add\">\n"
                f"          <Order>{idx}</Order>\n"
                f"          <Path>{escape(cmd)}</Path>\n"
                f"        </RunSynchronousCommand>"
            )
        return "      <RunSynchronous>\n" + "\n".join(blocks) + "\n      </RunSynchronous>"

    pe_block = ""
    if pe_cmds:
        pe_block = (
            "  <settings pass=\"windowsPE\">\n"
            "    <component name=\"Microsoft-Windows-Setup\" processorArchitecture=\"amd64\" "
            "publicKeyToken=\"31bf3856ad364e35\" language=\"neutral\" versionScope=\"nonSxS\">\n"
            f"{_run_sync(pe_cmds)}\n"
            "    </component>\n"
            "  </settings>\n"
        )

    spec_block = ""
    if spec_cmds:
        spec_block = (
            "  <settings pass=\"specialize\">\n"
            "    <component name=\"Microsoft-Windows-Deployment\" processorArchitecture=\"amd64\" "
            "publicKeyToken=\"31bf3856ad364e35\" language=\"neutral\" versionScope=\"nonSxS\">\n"
            f"{_run_sync(spec_cmds)}\n"
            "    </component>\n"
            "  </settings>\n"
        )

    oobe_inner = ""
    if opts.disable_data_collection:
        oobe_inner += (
            "      <OOBE>\n"
            "        <ProtectYourPC>3</ProtectYourPC>\n"
            "        <HideEULAPage>true</HideEULAPage>\n"
            "        <HideOnlineAccountScreens>true</HideOnlineAccountScreens>\n"
            "      </OOBE>\n"
        )
    if opts.create_local_user and opts.local_username.strip():
        uname = escape(opts.local_username.strip())
        oobe_inner += (
            "      <UserAccounts>\n"
            "        <LocalAccounts>\n"
            "          <LocalAccount wcm:action=\"add\">\n"
            f"            <Name>{uname}</Name>\n"
            "            <Group>Administrators</Group>\n"
            "            <Password><Value></Value><PlainText>true</PlainText></Password>\n"
            "          </LocalAccount>\n"
            "        </LocalAccounts>\n"
            "      </UserAccounts>\n"
        )
    if oobe_cmds:
        lines = []
        for idx, cmd in enumerate(oobe_cmds, 1):
            lines.append(
                f"        <SynchronousCommand wcm:action=\"add\">\n"
                f"          <Order>{idx}</Order>\n"
                f"          <CommandLine>{escape(cmd)}</CommandLine>\n"
                f"        </SynchronousCommand>"
            )
        oobe_inner += "      <FirstLogonCommands>\n" + "\n".join(lines) + "\n      </FirstLogonCommands>\n"

    oobe_block = ""
    if oobe_inner:
        oobe_block = (
            "  <settings pass=\"oobeSystem\">\n"
            "    <component name=\"Microsoft-Windows-Shell-Setup\" processorArchitecture=\"amd64\" "
            "publicKeyToken=\"31bf3856ad364e35\" language=\"neutral\" versionScope=\"nonSxS\">\n"
            f"{oobe_inner}"
            "    </component>\n"
            "  </settings>\n"
        )

    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<unattend xmlns="urn:schemas-microsoft-com:unattend" '
        'xmlns:wcm="http://schemas.microsoft.com/WMIConfig/2002/State">\n'
        f"{pe_block}{spec_block}{oobe_block}"
        "</unattend>\n"
    )
