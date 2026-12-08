"""Thread-safe latest-frame handoff."""

from __future__ import annotations

import threading
from pathlib import Path

from PIL import Image


class FrameBridge:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._image: Image.Image | None = None
        self._version = 0

    def __call__(self, image: Image.Image) -> None:
        with self._lock:
            self._image = image.copy()
            self._version += 1

    def latest(self) -> tuple[Image.Image | None, int]:
        with self._lock:
            image = self._image.copy() if self._image is not None else None
            return image, self._version

    def save(self, path: Path) -> Path | None:
        image, _version = self.latest()
        if image is None:
            return None
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path)
        return path
