"""CLI entry point for the CINDER virtual CardputerZero."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .device import CinderDevice
from .firmware import FEED_URL, FirmwareManager, valid_cinder_root
from .paths import VirtualPaths
from .window import VirtualWindow, run_first_run

try:
    import tkinter as tk
except Exception:  # pragma: no cover
    tk = None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cinder-virtual",
        description="Run Cinder and managed firmware in a virtual CardputerZero.",
    )
    parser.add_argument("--data-dir", type=Path, default=None,
                        help="virtual device data directory (default: per-user)")
    parser.add_argument("--cinder-root", type=Path, default=None,
                        help="run a local Cinder checkout instead of the managed root")
    parser.add_argument("--feed", default=FEED_URL,
                        help="Cinder OTA feed base URL or version.json")
    parser.add_argument("--scale", type=int, choices=(1, 2, 3), default=2)
    parser.add_argument("--host-radio", action="store_true",
                        help="use host Wi-Fi/Bluetooth/radio hardware")
    parser.add_argument("--allow-active", action="store_true",
                        help="allow active actions; isolated test hosts only")
    parser.add_argument("--webui", action="store_true",
                        help="also serve the browser mirror")
    parser.add_argument("--webui-port", type=int, default=None)
    parser.add_argument("--webui-host", default="127.0.0.1")
    parser.add_argument("--version", action="version",
                        version=f"CINDER Virtual {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if tk is None:
        print("cinder-virtual: tkinter is required. On Debian/Kali install "
              "python3-tk.", file=sys.stderr)
        return 1
    paths = VirtualPaths(args.data_dir)
    manager = FirmwareManager(paths, args.feed)
    base_args = list(sys.argv[1:] if argv is None else argv)
    host_radio = bool(args.host_radio)
    allow_active = bool(args.allow_active)
    root = args.cinder_root.expanduser() if args.cinder_root else manager.active_root()
    if root is None:
        result = run_first_run(manager, base_args)
        if not result:
            return 1
        root = Path(result["root"])
        host_radio = host_radio or bool(result.get("host_radio"))
        allow_active = allow_active or bool(result.get("allow_active"))
        if host_radio and "--host-radio" not in base_args:
            base_args.append("--host-radio")
        if allow_active and "--allow-active" not in base_args:
            base_args.append("--allow-active")
    root = Path(root)
    if not valid_cinder_root(root):
        print(f"cinder-virtual: not a Cinder root: {root}", file=sys.stderr)
        return 1
    try:
        device = CinderDevice(root, paths.cinder_data,
                              lab_mode=not allow_active,
                              host_radio=host_radio)
    except Exception as exc:
        print(f"cinder-virtual: cannot load Cinder: {exc}", file=sys.stderr)
        return 1
    if args.allow_active:
        print("cinder-virtual: WARNING active actions are allowed.", file=sys.stderr)
    if host_radio:
        print("cinder-virtual: host radio mode; monitor mode/Bluetooth may "
              "need root or CAP_NET_ADMIN.", file=sys.stderr)
    if getattr(device, "host_radio_error", ""):
        print(f"cinder-virtual: {device.host_radio_error}", file=sys.stderr)
    device.app.settings.webui_autostart = False
    if args.webui:
        try:
            ui = device.app.start_webui(
                port=args.webui_port or device.app.settings.webui_port,
                host=args.webui_host)
        except OSError as exc:
            print(f"cinder-virtual: web UI failed: {exc}", file=sys.stderr)
        else:
            for url in ui.urls:
                print(f"CINDER virtual web UI: {url}", flush=True)
    try:
        root_window = tk.Tk()
    except tk.TclError as exc:
        print(f"cinder-virtual: a desktop session is required: {exc}",
              file=sys.stderr)
        device.stop()
        return 1
    try:
        VirtualWindow(root_window, manager, device, paths, args.scale, base_args)
        root_window.mainloop()
    finally:
        device.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
