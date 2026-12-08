"""Host radio and firmware diagnostics for the virtual device."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from .firmware import read_cinder_version


def _run(argv: list[str], timeout: float = 4.0) -> str:
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout, errors="replace")
    except (OSError, subprocess.SubprocessError) as exc:
        return f"!{type(exc).__name__}: {exc}"
    text = (proc.stdout or proc.stderr or "").strip()
    return text or f"!exit {proc.returncode}"


def radio_report(root: Path, feed: str = "") -> list[str]:
    lines = ["# Virtual CardputerZero", ""]
    lines.append(f"cinder      {read_cinder_version(root) or '?'}")
    lines.append(f"firmware    {root}")
    if feed:
        lines.append(f"feed        {feed}")
    lines.append(f"euid        {os.geteuid()} "
                 f"({'root' if os.geteuid() == 0 else 'not root'})")
    lines.append("")
    lines.append("# Wi-Fi")
    iw_dev = _run(["iw", "dev"])
    lines += iw_dev.splitlines() if not iw_dev.startswith("!") else [iw_dev]
    iw_list = _run(["iw", "list"])
    if iw_list.startswith("!"):
        lines.append(iw_list)
    elif "monitor" in iw_list.lower():
        lines.append("monitor mode advertised by at least one phy: yes")
    else:
        lines.append("monitor mode advertised by at least one phy: no")
    nmcli = _run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "device", "status"])
    lines.append("nmcli:")
    lines += ["  " + row for row in nmcli.splitlines()]
    lines.append("")
    lines.append("# Bluetooth")
    lines.append("bluetoothctl:")
    lines += ["  " + row for row in _run(["bluetoothctl", "list"]).splitlines()]
    lines.append("")
    lines.append("# tools")
    for name in ("iw", "nmcli", "airmon-ng", "aircrack-ng", "hostapd",
                 "dnsmasq", "btmon", "btmgmt", "hcxdumptool", "tcpdump"):
        path = shutil.which(name)
        lines.append(f"{name:<14} {path or 'missing'}")
    lines.append("")
    lines.append("# emulators")
    for name in ("qemu-system-x86_64", "qemu-system-aarch64",
                 "qemu-system-riscv64", "qemu-system-xtensa"):
        path = shutil.which(name)
        lines.append(f"{name:<24} {path or 'missing'}")
    lines.append("")
    lines.append("# notes")
    lines.append("Monitor mode and btmon usually need root or CAP_NET_ADMIN.")
    lines.append("Active actions are still gated by --allow-active and scope.")
    return lines
