"""Per-user paths for the virtual CardputerZero."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "cinder-virtual-cardputer"
PACKAGE_ROOT = Path(__file__).resolve().parent.parent


def default_data_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA")
                    or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME")
                    or Path.home() / ".local" / "share")
    return base / APP_NAME


class VirtualPaths:
    """All mutable state lives under one data directory.

    ``runtime`` is the virtual device's firmware area; ``cinder_data`` is the
    Cinder settings/log/payload data directory, so OTA updates never touch it.
    """

    def __init__(self, data_dir: Path | str | None = None):
        self.data = Path(data_dir or default_data_dir()).expanduser()
        self.runtime = self.data / "runtime"
        self.versions = self.runtime / "versions"
        self.custom = self.runtime / "custom"
        self.slots = self.runtime / "slots"
        self.state = self.runtime / "state.json"
        self.downloads = self.data / "downloads"
        self.cinder_data = self.data / "cinder-data"
        self.screenshots = self.data / "screenshots"
        self.logs = self.data / "logs"
        for path in (self.data, self.runtime, self.versions, self.custom,
                     self.slots, self.downloads, self.cinder_data,
                     self.screenshots, self.logs):
            path.mkdir(parents=True, exist_ok=True)
