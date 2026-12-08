"""QEMU and external firmware launch command construction."""

from __future__ import annotations

from cinder_virtual import qemu
from cinder_virtual.paths import VirtualPaths


def test_command_slot_uses_its_command(tmp_path):
    paths = VirtualPaths(tmp_path / "data")
    slot = {"name": "esp32", "kind": "command",
            "command": ["qemu-system-xtensa", "-machine", "esp32s3"]}
    assert qemu.build_command(slot, paths) == [
        "qemu-system-xtensa", "-machine", "esp32s3"]


def test_image_slot_builds_qemu_argv(tmp_path):
    paths = VirtualPaths(tmp_path / "data")
    image = tmp_path / "cardputer.img"
    image.write_bytes(b"not really an image")
    slot = {
        "name": "cardputer", "kind": "image", "image": str(image),
        "arch": "x86_64", "memory": 1024, "emulator": "/bin/true",
        "extra_args": ["-no-reboot"],
    }
    argv = qemu.build_command(slot, paths)
    assert argv[0] == "/bin/true"
    assert "-m" in argv
    assert "1024" in argv
    assert "-no-reboot" in argv
    assert any("file=" in value for value in argv)
