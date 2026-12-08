"""Firmware roots, OTA checks and safe installs."""

from __future__ import annotations

import io
import tarfile
from pathlib import Path

import pytest

from cinder_virtual.firmware import (
    FirmwareManager,
    safe_extract,
    version_key,
    valid_cinder_root,
)
from cinder_virtual.paths import VirtualPaths


def make_root(path: Path, version: str = "1.2.3") -> Path:
    (path / "cinder").mkdir(parents=True)
    (path / "payloads").mkdir()
    (path / "cinder" / "version.py").write_text(
        f'__version__ = "{version}"\n', encoding="utf-8")
    (path / "cinder" / "app.py").write_text("", encoding="utf-8")
    return path


@pytest.fixture
def manager(tmp_path):
    paths = VirtualPaths(tmp_path / "data")
    return FirmwareManager(paths, "https://example.invalid/feed")


def test_version_ordering():
    assert version_key("0.42.0") > version_key("0.41.9")
    assert version_key("0.42") == (0, 42)


def test_install_folder_and_activate(manager, tmp_path):
    source = make_root(tmp_path / "source", "9.9.9")
    installed = manager.install_folder(source, "my-cinder")
    assert valid_cinder_root(installed)
    assert manager.active_root() == installed
    assert manager.active_version() == "9.9.9"
    entries = manager.entries()
    assert entries[0]["kind"] == "custom"
    assert entries[0]["active"] is True


def test_activate_and_rollback(manager, tmp_path):
    first = make_root(tmp_path / "first", "1.0.0")
    second = make_root(tmp_path / "second", "2.0.0")
    manager.install_folder(first, "first")
    manager.install_folder(second, "second")
    assert manager.active_version() == "2.0.0"
    row = next(row for row in manager.entries() if row["name"] == "first")
    manager.activate(row)
    assert manager.active_version() == "1.0.0"
    previous = manager.rollback()
    assert previous is not None
    assert manager.active_version() == "2.0.0"


def _tarball(source: Path, target: Path, prefix: str = "bundle") -> Path:
    with tarfile.open(target, "w:gz") as archive:
        for path in source.rglob("*"):
            archive.add(path, arcname=str(Path(prefix) / path.relative_to(source)))
    return target


def test_install_tarball_with_wrapped_root(manager, tmp_path):
    source = make_root(tmp_path / "source", "3.2.1")
    tarball = _tarball(source, tmp_path / "firmware.tar.gz")
    installed = manager.install_tarball(tarball, "tarball-cinder")
    assert valid_cinder_root(installed)
    assert manager.active_version() == "3.2.1"


def test_safe_extract_rejects_traversal(tmp_path):
    evil = tmp_path / "evil.tar.gz"
    data = b"owned"
    with tarfile.open(evil, "w:gz") as archive:
        info = tarfile.TarInfo("../outside")
        info.size = len(data)
        archive.addfile(info, io.BytesIO(data))
    with pytest.raises(ValueError):
        safe_extract(evil, tmp_path / "out")


def test_ota_check(manager, monkeypatch):
    import cinder_virtual.firmware as module

    monkeypatch.setattr(module, "fetch_json", lambda _url: {
        "version": "0.43.0", "artifact": "cinder.tar.gz", "sha256": "abc"})
    newer, manifest = manager.check_update("0.42.0")
    assert newer is True
    assert manifest["version"] == "0.43.0"
    newer, _ = manager.check_update("0.43.0")
    assert newer is False


def test_install_release_from_tarball(manager, tmp_path, monkeypatch):
    import cinder_virtual.firmware as module

    source = make_root(tmp_path / "release", "7.0.0")
    tarball = _tarball(source, tmp_path / "cinder-release.tar.gz", prefix=".")
    manifest = {"version": "7.0.0", "artifact": tarball.name, "sha256": "ignored"}

    def fake_download(_url, dest, _sha, _progress=None):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(tarball.read_bytes())
        return dest

    monkeypatch.setattr(module, "download_file", fake_download)
    root = manager.install_release(manifest)
    assert root == manager.paths.versions / "7.0.0"
    assert manager.active_version() == "7.0.0"
    assert valid_cinder_root(root)



def test_slots(manager, tmp_path):
    image = tmp_path / "firmware.img"
    image.write_bytes(b"image")
    manager.add_slot({"name": "linux-vm", "kind": "image", "image": str(image),
                      "arch": "x86_64", "memory": 1024})
    manager.add_slot({"name": "esp32", "kind": "command",
                      "command": ["qemu-system-xtensa", "-nographic"]})
    slots = {slot["name"]: slot for slot in manager.slots()}
    assert slots["linux-vm"]["arch"] == "x86_64"
    assert slots["esp32"]["kind"] == "command"
    manager.delete_slot("esp32")
    assert [slot["name"] for slot in manager.slots()] == ["linux-vm"]
