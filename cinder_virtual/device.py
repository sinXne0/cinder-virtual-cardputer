"""Load and run a Cinder root inside the virtual device."""

from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

from .frames import FrameBridge
from .keys import KeyEvent


class CinderDevice:
    """One running Cinder instance loaded from a managed firmware root."""

    def __init__(self, root: Path, data_dir: Path, lab_mode: bool = True,
                 host_radio: bool = False):
        self.root = Path(root).resolve()
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.lab_mode = lab_mode
        self.host_radio = host_radio
        self.bridge = FrameBridge()
        self.finished = threading.Event()
        self.error: BaseException | None = None
        self.exit_code: int | None = None
        self.thread: threading.Thread | None = None
        self.host_radio_error = ""
        self.app = self._load_app()

    def _load_app(self):
        root_text = str(self.root)
        if root_text not in sys.path:
            sys.path.insert(0, root_text)
        # Make Cinder resolve fonts and built-in payloads from this firmware
        # root, not from the host's /opt/cinder install.
        os.environ["CINDER_HOME"] = root_text
        os.environ["CINDER_INSTALLED"] = "1"
        import cinder.app as app_module
        loaded = Path(app_module.__file__).resolve()
        if self.root not in loaded.parents and loaded.parent != self.root:
            raise RuntimeError(
                f"a different Cinder is already loaded from {loaded}; "
                "restart the virtual device")
        try:
            app = app_module.App(sim=True, data_dir=self.data_dir,
                                 host_radio=self.host_radio)
        except TypeError:
            self.host_radio = False
            self.host_radio_error = (
                "this Cinder build has no host-radio mode; update Cinder to "
                "use real adapters")
            app = app_module.App(sim=True, data_dir=self.data_dir)
        if self.host_radio and not hasattr(app, "radio_sim"):
            # A pre-host-radio Cinder build cannot separate the virtual display
            # from host radio. Keep the virtual device usable, but be explicit.
            self.host_radio = False
            self.host_radio_error = (
                "this Cinder build has no host-radio mode; update Cinder to "
                "use real adapters")
            app = app_module.App(sim=True, data_dir=self.data_dir)
        app.lab_mode = self.lab_mode
        app.display.add_mirror(self.bridge)
        return app

    @property
    def version(self) -> str:
        from .firmware import read_cinder_version

        return read_cinder_version(self.root)

    def start(self) -> None:
        self.thread = threading.Thread(
            target=self._run, name="cinder-virtual-device", daemon=True)
        self.thread.start()

    def _run(self) -> None:
        try:
            self.exit_code = self.app.run()
        except BaseException as exc:
            self.error = exc
        finally:
            self.finished.set()

    def send(self, event: KeyEvent | None) -> None:
        if event is None:
            return
        try:
            self.app.input.source.feed(event)
        except Exception:
            pass

    def stop(self) -> None:
        self.app.running = False
        if self.thread is not None:
            self.thread.join(timeout=2.0)
