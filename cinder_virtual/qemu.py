"""Generic QEMU/external-emulator launch support for firmware slots."""

from __future__ import annotations

import shlex
import shutil
from pathlib import Path

from .paths import VirtualPaths

ARCH_BINARIES = {
    "aarch64": "qemu-system-aarch64",
    "arm": "qemu-system-arm",
    "x86_64": "qemu-system-x86_64",
    "riscv64": "qemu-system-riscv64",
    "xtensa": "qemu-system-xtensa",
    "xtensa-esp32s3": "qemu-system-xtensa",
}
DEFAULT_MACHINE = {
    "aarch64": "virt",
    "arm": "virt",
    "x86_64": "q35",
    "riscv64": "virt",
}


def _as_list(value) -> list[str]:
    if isinstance(value, str):
        return shlex.split(value)
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    return []


def build_command(slot: dict, paths: VirtualPaths) -> list[str]:
    """Build an external firmware launch command.

    Image slots use QEMU when ``emulator`` is not supplied.  Command slots run
    an arbitrary emulator/command, which is how users can bring an ESP32,
    CardputerZero Linux or other firmware image without this project pretending
    to implement every architecture.
    """
    command = _as_list(slot.get("command"))
    if command:
        return command

    image = Path(str(slot.get("image") or "")).expanduser()
    if not image.is_file():
        raise FileNotFoundError(f"firmware image not found: {image}")
    arch = str(slot.get("arch") or "x86_64")
    binary = str(slot.get("emulator") or ARCH_BINARIES.get(arch)
                 or ARCH_BINARIES["x86_64"])
    found = shutil.which(binary)
    if not found:
        raise FileNotFoundError(
            f"{binary} is not installed; install QEMU or add an emulator path")
    argv = [found]
    machine = str(slot.get("machine") or DEFAULT_MACHINE.get(arch) or "")
    if machine:
        argv += ["-M", machine]
    cpu = str(slot.get("cpu") or "")
    if cpu:
        argv += ["-cpu", cpu]
    memory = int(slot.get("memory") or 2048)
    argv += ["-m", str(max(256, memory))]
    argv += ["-drive", str(slot.get("drive") or
                           f"file={image},format=raw,if=virtio")]
    if str(slot.get("display", "gtk")) != "none":
        argv += ["-display", str(slot.get("display") or "gtk")]
    if arch in ("aarch64", "arm", "riscv64"):
        argv += ["-device", "virtio-gpu-pci", "-device", "virtio-keyboard-pci"]
    elif arch == "x86_64":
        argv += ["-device", "virtio-vga", "-device", "virtio-keyboard-pci"]
    serial = slot.get("serial")
    if serial:
        argv += ["-serial", str(serial)]
    else:
        log_path = paths.logs / f"qemu-{slot.get('name', 'firmware')}.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        argv += ["-serial", f"file:{log_path}"]
    argv += _as_list(slot.get("extra_args"))
    return argv
