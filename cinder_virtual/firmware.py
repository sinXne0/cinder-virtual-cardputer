"""Managed Cinder firmware roots, OTA releases and custom slots."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

from .paths import VirtualPaths

FEED_URL = "https://sinXne0.github.io/cinder-field-console"
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
VERSION_RE = re.compile(r'__version__\s*=\s*"([^"]+)"')
Progress = Callable[[int, int], None] | None


def version_key(value: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", value or "")) or (0,)


def feed_manifest_url(base: str = FEED_URL) -> str:
    value = (base or FEED_URL).strip().rstrip("/")
    return value if value.endswith(".json") else value + "/version.json"


def fetch_json(url: str, timeout: float = 12.0) -> dict:
    request = urllib.request.Request(
        url, headers={"User-Agent": "CinderVirtual/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read().decode("utf-8", "replace"))
    if not isinstance(data, dict):
        raise ValueError("feed is not a JSON object")
    return data


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_cinder_version(root: Path) -> str:
    try:
        text = (Path(root) / "cinder" / "version.py").read_text(
            encoding="utf-8")
    except OSError:
        return ""
    match = VERSION_RE.search(text)
    return match.group(1) if match else ""


def valid_cinder_root(root: Path) -> bool:
    root = Path(root)
    return ((root / "cinder" / "app.py").is_file()
            and (root / "cinder" / "version.py").is_file()
            and (root / "payloads").is_dir())


def safe_extract(tarball: Path, dest: Path) -> None:
    """Extract a source tarball without path traversal or links."""
    dest = Path(dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(tarball, "r:*") as archive:
        for member in archive.getmembers():
            if member.issym() or member.islnk():
                raise ValueError(f"refusing link in tarball: {member.name}")
            if member.isdev() or member.isfifo():
                raise ValueError(f"refusing special file: {member.name}")
            name = member.name.replace("\\", "/")
            if name.startswith("/") or ".." in Path(name).parts:
                raise ValueError(f"unsafe path in tarball: {member.name}")
            target = (dest / name).resolve()
            if target != dest and dest not in target.parents:
                raise ValueError(f"tarball escapes destination: {member.name}")
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            source = archive.extractfile(member)
            if source is None:
                continue
            with source, target.open("wb") as output:
                shutil.copyfileobj(source, output)
            try:
                os.chmod(target, member.mode & 0o777)
            except OSError:
                pass


def _normalise_root(directory: Path) -> Path:
    directory = Path(directory)
    if valid_cinder_root(directory):
        return directory
    children = [child for child in directory.iterdir() if child.is_dir()]
    for child in children:
        if valid_cinder_root(child):
            return child
    return directory


def _safe_name(value: str) -> str:
    name = str(value or "").strip()
    if not NAME_RE.match(name):
        raise ValueError("name must use letters, digits, dot, dash or underscore")
    return name


def download_file(url: str, dest: Path, sha256: str = "",
                  progress: Progress = None) -> Path:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        url, headers={"User-Agent": "CinderVirtual/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response, \
            dest.open("wb") as output:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = response.read(1024 * 128)
            if not chunk:
                break
            output.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    if sha256:
        actual = sha256_file(dest)
        if actual.lower() != str(sha256).lower():
            dest.unlink(missing_ok=True)
            raise ValueError(f"checksum mismatch: {actual}")
    return dest


class FirmwareManager:
    """Owns the managed Cinder roots and external firmware slots."""

    def __init__(self, paths: VirtualPaths, feed_url: str = FEED_URL):
        self.paths = paths
        self.feed_url = feed_url or FEED_URL

    # -- state --------------------------------------------------------->--
    def _load_state(self) -> dict:
        try:
            data = json.loads(self.paths.state.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        data.setdefault("active", None)
        data.setdefault("history", [])
        if not isinstance(data["history"], list):
            data["history"] = []
        return data

    def _save_state(self, state: dict) -> None:
        self.paths.state.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.paths.state.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.paths.state)

    def _entry(self, root: Path, kind: str, name: str,
               version: str = "") -> dict:
        try:
            relative = root.resolve().relative_to(self.paths.runtime.resolve())
        except ValueError:
            relative = root
        return {
            "root": str(relative).replace("\\", "/"),
            "kind": kind,
            "name": name,
            "version": version or read_cinder_version(root),
        }

    def _root_from_entry(self, entry: dict) -> Path:
        root = Path(str(entry.get("root") or ""))
        return root if root.is_absolute() else self.paths.runtime / root

    @property
    def active(self) -> dict | None:
        entry = self._load_state().get("active")
        if not isinstance(entry, dict):
            return None
        root = self._root_from_entry(entry)
        return entry if valid_cinder_root(root) else None

    def active_root(self) -> Path | None:
        entry = self.active
        return self._root_from_entry(entry) if entry else None

    def active_version(self) -> str:
        entry = self.active
        return str(entry.get("version") or "") if entry else ""

    def _activate_entry(self, entry: dict) -> None:
        state = self._load_state()
        old = state.get("active")
        if isinstance(old, dict) and old != entry:
            state["history"] = [old] + [
                row for row in state["history"]
                if isinstance(row, dict) and row != old
            ][:9]
        state["active"] = entry
        self._save_state(state)

    def activate(self, entry: dict) -> None:
        root = self._root_from_entry(entry)
        if not valid_cinder_root(root):
            raise ValueError("not a Cinder source root")
        self._activate_entry(self._entry(
            root, str(entry.get("kind") or "release"),
            str(entry.get("name") or root.name),
            str(entry.get("version") or "")))

    def rollback(self) -> dict | None:
        state = self._load_state()
        while state["history"]:
            entry = state["history"].pop(0)
            root = self._root_from_entry(entry)
            if valid_cinder_root(root):
                state["active"] = entry
                self._save_state(state)
                return entry
        return None

    # -- installed Cinder roots ----------------------------------------->--
    def entries(self) -> list[dict]:
        rows = []
        active = self.active
        for root, kind in (
            *[(path, "release") for path in self.paths.versions.iterdir()
              if path.is_dir() and not path.name.startswith(".")],
            *[(path, "custom") for path in self.paths.custom.iterdir()
              if path.is_dir() and not path.name.startswith(".")],
        ):
            if not valid_cinder_root(root):
                continue
            entry = self._entry(root, kind, root.name)
            entry["active"] = bool(active and active.get("root") == entry["root"])
            rows.append(entry)
        rows.sort(key=lambda row: (row["kind"] != "release",
                                   version_key(row.get("version", "")),
                                   row["name"]))
        return rows

    def _unique_custom_path(self, name: str) -> Path:
        base = _safe_name(name)
        target = self.paths.custom / base
        if not target.exists():
            return target
        stamp = time.strftime("%Y%m%d-%H%M%S")
        return self.paths.custom / f"{base}-{stamp}"

    def install_release(self, manifest: dict | None = None,
                        progress: Progress = None) -> Path:
        manifest = manifest or self.check_update()[1]
        version = str(manifest.get("version") or "").strip()
        if not version:
            raise ValueError("feed has no version")
        target = self.paths.versions / _safe_name(version)
        if (valid_cinder_root(target)
                and read_cinder_version(target) == version):
            self._activate_entry(self._entry(target, "release", version))
            return target
        artifact = str(manifest.get("artifact") or "").strip()
        sha256 = str(manifest.get("sha256") or "").strip()
        if not artifact or not sha256:
            raise ValueError("feed has no artifact/checksum")
        base = (self.feed_url or FEED_URL).rstrip("/")
        if base.endswith(".json"):
            base = base.rsplit("/", 1)[0]
        url = urllib.parse.urljoin(base + "/", artifact)
        download = self.paths.downloads / Path(artifact).name
        if not download.is_file() or sha256_file(download) != sha256.lower():
            download_file(url, download, sha256, progress)
        staging = Path(tempfile.mkdtemp(
            prefix=".install-", dir=self.paths.versions))
        try:
            safe_extract(download, staging)
            root = _normalise_root(staging)
            if read_cinder_version(root) != version:
                raise ValueError("tarball version does not match feed")
            if not valid_cinder_root(root):
                raise ValueError("tarball is not a Cinder source tree")
            if target.exists():
                shutil.rmtree(target)
            shutil.move(str(root), str(target))
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        self._activate_entry(self._entry(target, "release", version))
        return target

    def install_folder(self, source: Path, name: str = "") -> Path:
        source = Path(source).expanduser().resolve()
        if not valid_cinder_root(source):
            raise ValueError("folder is not a Cinder source tree")
        target = self._unique_custom_path(name or source.name)
        shutil.copytree(source, target)
        self._activate_entry(self._entry(target, "custom", target.name))
        return target

    def install_tarball(self, tarball: Path, name: str = "") -> Path:
        tarball = Path(tarball).expanduser().resolve()
        if not tarball.is_file():
            raise ValueError("tarball not found")
        target = self._unique_custom_path(name or tarball.stem)
        staging = Path(tempfile.mkdtemp(
            prefix=".custom-", dir=self.paths.custom))
        try:
            safe_extract(tarball, staging)
            root = _normalise_root(staging)
            if not valid_cinder_root(root):
                raise ValueError("tarball is not a Cinder source tree")
            if target.exists():
                shutil.rmtree(target)
            shutil.move(str(root), str(target))
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        self._activate_entry(self._entry(target, "custom", target.name))
        return target

    # -- OTA ------------------------------------------------------------>--
    def check_update(self, current_version: str = "") -> tuple[bool, dict]:
        manifest = fetch_json(feed_manifest_url(self.feed_url))
        current = current_version or self.active_version()
        remote = str(manifest.get("version") or "")
        newer = version_key(remote) > version_key(current)
        return newer, manifest

    def update_available(self, current_version: str = "") -> tuple[bool, dict]:
        return self.check_update(current_version)

    # -- external firmware slots --------------------------------------->--
    def slots(self) -> list[dict]:
        rows = []
        for path in sorted(self.paths.slots.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and data.get("name"):
                data["_manifest"] = str(path)
                rows.append(data)
        return rows

    def add_slot(self, data: dict) -> Path:
        name = _safe_name(str(data.get("name") or ""))
        kind = str(data.get("kind") or "")
        if kind not in ("image", "command"):
            raise ValueError("slot kind must be image or command")
        if kind == "image":
            image = str(data.get("image") or "").strip()
            if not image:
                raise ValueError("image slot needs an image path")
            if not Path(image).expanduser().is_file():
                raise ValueError(f"image not found: {image}")
        if kind == "command" and not data.get("command"):
            raise ValueError("command slot needs a command")
        payload = dict(data)
        payload["name"] = name
        payload["kind"] = kind
        target = self.paths.slots / f"{name}.json"
        target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return target

    def delete_slot(self, name: str) -> None:
        target = self.paths.slots / f"{_safe_name(name)}.json"
        target.unlink(missing_ok=True)

    def launch_slot(self, name: str) -> subprocess.Popen:
        from . import qemu

        for slot in self.slots():
            if slot.get("name") == name:
                command = qemu.build_command(slot, self.paths)
                log_path = self.paths.logs / f"{name}.log"
                log = log_path.open("ab")
                try:
                    process = subprocess.Popen(
                        command, stdout=log, stderr=log,
                        stdin=subprocess.DEVNULL, start_new_session=True)
                except Exception:
                    log.close()
                    raise
                log.close()
                return process
        raise ValueError(f"slot not found: {name}")
