"""Tk window, first-run installer and firmware manager."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog
except Exception:  # pragma: no cover - headless Python builds
    tk = None

from PIL import Image

from .device import CinderDevice
from .diagnostics import radio_report
from .firmware import FirmwareManager
from .keys import parse_key, to_key_event
from .paths import PACKAGE_ROOT, VirtualPaths

WIDTH = 320
HEIGHT = 170
DEFAULT_SCALE = 2


def _package_python() -> list[str]:
    return [sys.executable, "-m", "cinder_virtual"]


def _launch_env() -> dict:
    env = os.environ.copy()
    existing = env.get("PYTHONPATH", "")
    root = str(PACKAGE_ROOT)
    env["PYTHONPATH"] = root + (os.pathsep + existing if existing else "")
    return env


def _spawn(args: list[str]) -> subprocess.Popen:
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess,
                                          "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(_package_python() + args, env=_launch_env(),
                            cwd=str(PACKAGE_ROOT), **kwargs)


def _strip_option(args: list[str], name: str) -> list[str]:
    out = []
    index = 0
    while index < len(args):
        value = args[index]
        if value == name:
            index += 1
            if index < len(args) and not args[index].startswith("-"):
                index += 1
            continue
        if value.startswith(name + "="):
            index += 1
            continue
        out.append(value)
        index += 1
    return out


def run_first_run(manager: FirmwareManager, args: list[str]) -> dict | None:
    """Small installer shown before Cinder exists."""
    if tk is None:
        return None
    root = tk.Tk()
    root.title("CINDER Virtual CardputerZero — first run")
    root.configure(bg="#080c10")
    root.resizable(False, False)
    result: dict = {}
    state = {"busy": False}

    shell = tk.Frame(root, bg="#0f1519", highlightbackground="#36c9b2",
                     highlightthickness=1)
    shell.pack(padx=16, pady=16)
    tk.Label(shell, text="CINDER", bg="#0f1519", fg="#36c9b2",
             font=("DejaVu Sans Mono", 20, "bold")).pack(pady=(18, 2))
    tk.Label(shell, text="VIRTUAL CARDPUTERZERO", bg="#0f1519", fg="#6f858c",
             font=("DejaVu Sans Mono", 9, "bold")).pack()
    tk.Label(
        shell, justify="left", anchor="w", bg="#0f1519", fg="#b9c7cf",
        font=("DejaVu Sans Mono", 10), padx=18, pady=14,
        text=("No Cinder firmware is installed in this virtual device.\n\n"
              "Install the current release from the network, or point the\n"
              "virtual device at a local Cinder checkout / source tarball."),
    ).pack(fill="x")
    status = tk.Label(shell, text="", bg="#0f1519", fg="#94a3ad",
                      font=("DejaVu Sans Mono", 9), anchor="w")
    status.pack(fill="x", padx=18)

    host_var = tk.BooleanVar(value="--host-radio" in args)
    active_var = tk.BooleanVar(value="--allow-active" in args)

    def finish(root_path: Path | None) -> None:
        if root_path is None:
            return
        result.update({
            "root": root_path,
            "host_radio": host_var.get(),
            "allow_active": active_var.get(),
        })
        root.destroy()

    def progress(done: int, total: int) -> None:
        text = f"downloading {done // 1024} KiB"
        if total:
            text += f" / {total // 1024} KiB"
        root.after(0, lambda: status.config(text=text))

    def install_latest() -> None:
        if state["busy"]:
            return
        state["busy"] = True
        status.config(text="checking the Cinder release feed…")

        def work() -> None:
            try:
                _newer, manifest = manager.check_update("")
                path = manager.install_release(manifest, progress)
            except Exception as exc:
                root.after(0, lambda error=exc: _failed(error))
                return
            root.after(0, lambda: finish(path))

        threading.Thread(target=work, daemon=True).start()

    def _failed(exc: Exception) -> None:
        state["busy"] = False
        status.config(text=f"failed: {exc}")
        messagebox.showerror("Cinder installer", str(exc), parent=root)

    def install_folder() -> None:
        folder = filedialog.askdirectory(parent=root,
                                         title="Select a Cinder source folder")
        if not folder:
            return
        try:
            path = manager.install_folder(Path(folder), Path(folder).name)
        except Exception as exc:
            _failed(exc)
            return
        finish(path)

    def install_tarball() -> None:
        path = filedialog.askopenfilename(
            parent=root, title="Select a Cinder source tarball",
            filetypes=[("Tarballs", "*.tar.gz *.tgz *.tar.xz *.tar"), ("All", "*")])
        if not path:
            return
        try:
            target = manager.install_tarball(Path(path), Path(path).stem)
        except Exception as exc:
            _failed(exc)
            return
        finish(target)

    buttons = tk.Frame(shell, bg="#0f1519")
    buttons.pack(fill="x", padx=18, pady=(12, 8))
    for label, command in (
        ("Install latest Cinder", install_latest),
        ("Use Cinder folder…", install_folder),
        ("Use source tarball…", install_tarball),
        ("Quit", root.destroy),
    ):
        tk.Button(buttons, text=label, command=command, takefocus=0,
                  relief="flat", bg="#172027", fg="#cfe5e0",
                  activebackground="#24343b", activeforeground="#3ee0c2",
                  font=("DejaVu Sans Mono", 9, "bold"), padx=10, pady=6).pack(
                      side="left", padx=(0, 6))
    options = tk.Frame(shell, bg="#0f1519")
    options.pack(fill="x", padx=18, pady=(0, 16))
    tk.Checkbutton(options, text="Use host radio hardware", variable=host_var,
                   bg="#0f1519", fg="#b9c7cf", selectcolor="#172027",
                   activebackground="#0f1519", activeforeground="#36c9b2",
                   font=("DejaVu Sans Mono", 9)).pack(anchor="w")
    tk.Checkbutton(options, text="Allow active actions (unsafe default)",
                   variable=active_var, bg="#0f1519", fg="#b9c7cf",
                   selectcolor="#172027", activebackground="#0f1519",
                   activeforeground="#36c9b2",
                   font=("DejaVu Sans Mono", 9)).pack(anchor="w")
    root.mainloop()
    return result or None


class FirmwareWindow:
    def __init__(self, parent: "VirtualWindow"):
        self.parent = parent
        self.manager = parent.manager
        self.win = tk.Toplevel(parent.root)
        self.win.title("Firmware & updates")
        self.win.configure(bg="#0b1013")
        self.win.geometry("560x430")
        self.rows: list[dict] = []
        self.status = tk.StringVar(value="")
        tk.Label(self.win, text="CINDER FIRMWARE", bg="#0b1013", fg="#36c9b2",
                 font=("DejaVu Sans Mono", 12, "bold")).pack(
                     anchor="w", padx=14, pady=(12, 2))
        tk.Label(self.win, text="Managed Cinder roots and external firmware slots",
                 bg="#0b1013", fg="#6f858c",
                 font=("DejaVu Sans Mono", 9)).pack(anchor="w", padx=14)
        body = tk.Frame(self.win, bg="#0b1013")
        body.pack(fill="both", expand=True, padx=14, pady=10)
        scroll = tk.Scrollbar(body)
        scroll.pack(side="right", fill="y")
        self.list = tk.Listbox(body, bg="#0e151a", fg="#d8e2e8",
                               selectbackground="#1f3b3a", selectforeground="#3ee0c2",
                               font=("DejaVu Sans Mono", 9), activestyle="none",
                               yscrollcommand=scroll.set, exportselection=False)
        self.list.pack(side="left", fill="both", expand=True)
        scroll.config(command=self.list.yview)
        self.list.bind("<Double-Button-1>", lambda _event: self.activate())
        tk.Label(self.win, textvariable=self.status, bg="#0b1013", fg="#94a3ad",
                 anchor="w", font=("DejaVu Sans Mono", 9)).pack(
                     fill="x", padx=14)
        buttons = tk.Frame(self.win, bg="#0b1013")
        buttons.pack(fill="x", padx=14, pady=(6, 12))
        for label, command in (
            ("Activate", self.activate),
            ("Rollback", self.rollback),
            ("Install update", self.parent.install_update),
            ("Folder…", self.parent.install_folder),
            ("Tarball…", self.parent.install_tarball),
            ("Add image…", self.parent.add_image_slot),
            ("Add command…", self.parent.add_command_slot),
            ("Launch", self.launch),
            ("Delete slot", self.delete),
            ("Close", self.win.destroy),
        ):
            tk.Button(buttons, text=label, command=command, takefocus=0,
                      relief="flat", bg="#172027", fg="#cfe5e0",
                      activebackground="#24343b", activeforeground="#3ee0c2",
                      font=("DejaVu Sans Mono", 8, "bold"), padx=6,
                      pady=4).pack(side="left", padx=(0, 4))
        self.refresh()

    def refresh(self) -> None:
        self.rows = []
        self.list.delete(0, tk.END)
        for entry in self.manager.entries():
            active = "  ACTIVE" if entry.get("active") else ""
            self.list.insert(tk.END,
                             f"Cinder {entry.get('version') or '?'}  "
                             f"[{entry.get('kind')}]  {entry.get('name')}{active}")
            self.rows.append(entry)
        for slot in self.manager.slots():
            kind = slot.get("kind")
            detail = slot.get("arch") or " ".join(
                str(part) for part in (slot.get("command") or [])[:3])
            self.list.insert(tk.END, f"{kind}: {slot.get('name')}  {detail}")
            self.rows.append(slot)
        self.status.set(
            f"active: {self.manager.active_version() or 'none'} · "
            f"data: {self.parent.paths.data}")

    def selected(self) -> dict | None:
        selection = self.list.curselection()
        if not selection:
            return None
        index = int(selection[0])
        return self.rows[index] if 0 <= index < len(self.rows) else None

    def activate(self) -> None:
        row = self.selected()
        if not row or row.get("kind") not in ("release", "custom"):
            self.status.set("select a Cinder root")
            return
        try:
            self.manager.activate(row)
        except Exception as exc:
            messagebox.showerror("Firmware", str(exc), parent=self.win)
            return
        if messagebox.askyesno(
                "Restart Cinder",
                "Firmware selected. Restart the virtual device now?",
                parent=self.win):
            self.parent.restart_app(managed=True)

    def rollback(self) -> None:
        entry = self.manager.rollback()
        if entry is None:
            self.status.set("nothing to roll back to")
            return
        if messagebox.askyesno(
                "Rollback",
                f"Restored {entry.get('version') or entry.get('name')}. Restart now?",
                parent=self.win):
            self.parent.restart_app(managed=True)

    def launch(self) -> None:
        row = self.selected()
        if not row or "kind" not in row or row.get("kind") not in ("image", "command"):
            self.status.set("select an image or command slot")
            return
        try:
            self.parent.manager.launch_slot(str(row.get("name")))
        except Exception as exc:
            messagebox.showerror("Launch firmware", str(exc), parent=self.win)
            return
        self.status.set(f"launched {row.get('name')}; see {self.parent.paths.logs}")

    def delete(self) -> None:
        row = self.selected()
        if not row or row.get("kind") not in ("image", "command"):
            self.status.set("only external slots can be deleted here")
            return
        if messagebox.askyesno("Delete slot",
                               f"Remove {row.get('name')}?", parent=self.win):
            self.parent.manager.delete_slot(str(row.get("name")))
            self.refresh()


class VirtualWindow:
    def __init__(self, root: tk.Tk, manager: FirmwareManager,
                 device: CinderDevice, paths: VirtualPaths, scale: int,
                 base_args: list[str]):
        self.root = root
        self.manager = manager
        self.device = device
        self.paths = paths
        self.scale = scale
        self.base_args = list(base_args)
        self.host_radio = bool(device.host_radio)
        self.lab_mode = bool(device.lab_mode)
        self.image_id = None
        self.photo = None
        self.last_version = -1
        self.last_status = 0.0
        self.note = ""
        self.note_until = 0.0
        self._build()
        self.device.start()
        self.root.after(16, self._pump)

    def _build(self) -> None:
        self.root.title(f"CINDER — Virtual CardputerZero {self.device.version}")
        self.root.configure(bg="#07090b")
        self.root.resizable(False, False)
        self._build_menu()
        shell = tk.Frame(self.root, bg="#0f1519", highlightbackground="#24343a",
                         highlightthickness=1)
        shell.pack(padx=16, pady=16)
        header = tk.Frame(shell, bg="#0f1519")
        header.pack(fill="x", padx=14, pady=(12, 2))
        tk.Label(header, text="CARDPUTERZERO", bg="#0f1519", fg="#36c9b2",
                 font=("DejaVu Sans Mono", 10, "bold")).pack(side="left")
        led = tk.Canvas(header, width=10, height=10, bg="#0f1519",
                        highlightthickness=0)
        led.pack(side="left", padx=(8, 0))
        led.create_oval(2, 2, 8, 8, fill="#176b5c", outline="#36c9b2")
        tk.Label(header, text="VIRTUAL", bg="#0f1519", fg="#5c7078",
                 font=("DejaVu Sans Mono", 9, "bold")).pack(side="right")
        screen_border = tk.Frame(shell, bg="#040607",
                                 highlightbackground="#36c9b2",
                                 highlightthickness=1)
        screen_border.pack(padx=14, pady=(8, 8))
        self.screen = tk.Canvas(screen_border, width=WIDTH * self.scale,
                                height=HEIGHT * self.scale, bg="#000",
                                highlightthickness=0)
        self.screen.pack(padx=6, pady=6)
        self.placeholder = self.screen.create_text(
            WIDTH * self.scale // 2, HEIGHT * self.scale // 2,
            text="starting CINDER…", fill="#36c9b2",
            font=("DejaVu Sans Mono", 12, "bold"))
        self.status_var = tk.StringVar(value="starting")
        tk.Label(shell, textvariable=self.status_var, bg="#0f1519",
                 fg="#7f9298", anchor="w",
                 font=("DejaVu Sans Mono", 9)).pack(fill="x", padx=14,
                                                    pady=(0, 4))
        keys = tk.Frame(shell, bg="#0f1519")
        keys.pack(fill="x", padx=14, pady=(0, 4))
        for label, key, width in (
            ("ESC", "esc", 4), ("TAB", "tab", 4), ("←", "left", 3),
            ("↑", "up", 3), ("↓", "down", 3), ("→", "right", 3),
            ("ENTER", "enter", 7), ("⌫", "backspace", 3), ("HELP", "help", 4),
        ):
            self._key_button(keys, label, key, width)
        actions = tk.Frame(shell, bg="#0f1519")
        actions.pack(fill="x", padx=14, pady=(2, 12))
        for label, command in (
            ("Screenshot", self.screenshot),
            ("Firmware", self.open_firmware),
            ("Update", self.install_update),
            ("Key help", self.show_keys),
            ("Quit", self.quit),
        ):
            tk.Button(actions, text=label, command=command, takefocus=0,
                      relief="flat", bd=0, padx=10, pady=4, bg="#172027",
                      fg="#cfe5e0", activebackground="#24343b",
                      activeforeground="#3ee0c2", highlightthickness=1,
                      highlightbackground="#2a3a41",
                      font=("DejaVu Sans Mono", 9, "bold")).pack(
                          side="left", padx=(0, 6))
        tk.Label(actions, text="F12 screenshot · Ctrl+Q quit",
                 bg="#0f1519", fg="#41545b",
                 font=("DejaVu Sans Mono", 8)).pack(side="right")
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self.root.bind("<KeyPress>", self._on_key)
        self.root.focus_set()

    def _build_menu(self) -> None:
        menu = tk.Menu(self.root)
        device = tk.Menu(menu, tearoff=0)
        device.add_command(label="Firmware manager…", command=self.open_firmware)
        device.add_command(label="Check / install Cinder update…",
                           command=self.install_update)
        device.add_command(label="Radio diagnostics…",
                           command=self.show_diagnostics)
        device.add_separator()
        radio = "on" if self.host_radio else "off"
        active = "on" if not self.lab_mode else "off"
        device.add_command(label=f"Host radio: {radio}",
                           command=self.toggle_host_radio)
        device.add_command(label=f"Allow active actions: {active}",
                           command=self.toggle_active)
        device.add_separator()
        device.add_command(label="Restart virtual device", command=self.restart_app)
        device.add_command(label="Quit", command=self.quit)
        menu.add_cascade(label="Device", menu=device)
        help_menu = tk.Menu(menu, tearoff=0)
        help_menu.add_command(label="Keyboard", command=self.show_keys)
        help_menu.add_command(label="About", command=self.about)
        menu.add_cascade(label="Help", menu=help_menu)
        self.root.config(menu=menu)

    def _key_button(self, parent, label: str, key: str, width: int) -> None:
        def press() -> None:
            self.device.send(parse_key(key))
            self.root.focus_set()

        tk.Button(parent, text=label, command=press, width=width,
                  takefocus=0, relief="flat", bd=0, padx=4, pady=3,
                  bg="#172027", fg="#cfe5e0", activebackground="#24343b",
                  activeforeground="#3ee0c2", highlightthickness=1,
                  highlightbackground="#2a3a41",
                  font=("DejaVu Sans Mono", 9, "bold")).pack(
                      side="left", padx=2)

    def _pump(self) -> None:
        image, frame = self.device.bridge.latest()
        if image is not None and frame != self.last_version:
            from PIL import ImageTk

            self.photo = ImageTk.PhotoImage(
                image.resize((WIDTH * self.scale, HEIGHT * self.scale),
                             Image.NEAREST))
            if self.image_id is None:
                self.screen.delete(self.placeholder)
                self.image_id = self.screen.create_image(
                    0, 0, anchor="nw", image=self.photo)
            else:
                self.screen.itemconfig(self.image_id, image=self.photo)
            self.last_version = frame
        now = time.monotonic()
        if now - self.last_status > 0.5:
            self.last_status = now
            if self.note and now < self.note_until:
                self.status_var.set(self.note)
            else:
                self.note = ""
                radio = "host radio" if self.host_radio else "simulated radio"
                safety = "active blocked" if self.lab_mode else "active allowed"
                self.status_var.set(
                    f"SIM · {self.device.version} · frame {frame} · "
                    f"{radio} · {safety} · {self.manager.active_version() or 'dev'}")
        if self.device.finished.is_set():
            if self.device.error is not None:
                messagebox.showerror(
                    "Virtual CardputerZero",
                    f"Cinder stopped:\n\n{self.device.error}")
            self.root.destroy()
            return
        self.root.after(16, self._pump)

    def _on_key(self, event) -> str:
        if event.keysym == "F12":
            self.screenshot()
            return "break"
        key = to_key_event(event)
        if key is not None:
            self.device.send(key)
        return "break"

    def _set_note(self, text: str, seconds: float = 3.0) -> None:
        self.note = text
        self.note_until = time.monotonic() + seconds

    def screenshot(self) -> None:
        path = self.device.bridge.save(
            self.paths.screenshots / time.strftime("cinder-%Y%m%d-%H%M%S.png"))
        if path is None:
            self._set_note("no frame yet")
            return
        self._set_note(f"saved {path.name}")
        print(f"cinder-virtual: screenshot {path}", flush=True)

    def show_keys(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Virtual keyboard")
        win.configure(bg="#0b1013")
        text = (
            "Arrows / Z X C F     move in menus\n"
            "Enter                 open, run or confirm\n"
            "Esc                   back\n"
            "Tab                   next field or dialog choice\n"
            "/                     filter a list\n"
            "F1 or HELP            key help\n"
            "Alt + Z/X/C/F         cursor movement in text fields\n"
            "Ctrl+Q                quit the console\n"
            "F12                   save a screenshot\n\n"
            "Type normally on your computer keyboard.\n"
            "Active radio actions need host radio + --allow-active."
        )
        tk.Label(win, text=text, justify="left", anchor="nw", bg="#0b1013",
                 fg="#b9c7cf", font=("DejaVu Sans Mono", 10),
                 padx=18, pady=16).pack()
        tk.Button(win, text="Close", command=win.destroy, takefocus=0,
                  bg="#36c9b2", fg="#04110f", relief="flat",
                  font=("DejaVu Sans Mono", 10, "bold")).pack(pady=(0, 14))
        win.bind("<Escape>", lambda _event: win.destroy())

    def about(self) -> None:
        messagebox.showinfo(
            "Virtual CardputerZero",
            "Runs the real Cinder UI in a desktop window.\n\n"
            f"Active firmware: {self.device.version}\n"
            f"Data: {self.paths.data}\n\n"
            "Cinder updates are installed into the virtual device, never "
            "the host /opt/cinder tree.",
            parent=self.root)

    def open_firmware(self) -> None:
        FirmwareWindow(self)

    def show_diagnostics(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Radio diagnostics")
        win.configure(bg="#0b1013")
        win.geometry("680x520")
        body = tk.Frame(win, bg="#0b1013")
        body.pack(fill="both", expand=True, padx=12, pady=12)
        scroll = tk.Scrollbar(body)
        scroll.pack(side="right", fill="y")
        text = tk.Text(body, bg="#0e151a", fg="#d8e2e8", insertbackground="#36c9b2",
                       font=("DejaVu Sans Mono", 9), wrap="none",
                       yscrollcommand=scroll.set)
        text.pack(side="left", fill="both", expand=True)
        scroll.config(command=text.yview)
        text.insert("1.0", "\n".join(radio_report(
            self.device.root, self.manager.feed_url)))
        text.config(state="disabled")
        tk.Button(win, text="Close", command=win.destroy, takefocus=0,
                  bg="#36c9b2", fg="#04110f", relief="flat",
                  font=("DejaVu Sans Mono", 9, "bold")).pack(pady=(0, 10))

    def install_update(self) -> None:
        current = self.device.version
        self._set_note("checking the Cinder feed…", 10)

        def work() -> None:
            try:
                newer, manifest = self.manager.check_update(current)
                if not newer:
                    self.root.after(0, lambda: self._done_update(
                        f"up to date ({current})", False))
                    return
                version = str(manifest.get("version"))
                self.root.after(0, lambda: self._set_note(
                    f"downloading Cinder {version}…", 30))
                self.manager.install_release(manifest)
            except Exception as exc:
                self.root.after(0, lambda error=exc: messagebox.showerror(
                    "Cinder update", str(error), parent=self.root))
                return
            self.root.after(0, lambda: self._done_update(
                f"Cinder {version} installed", True))

        threading.Thread(target=work, daemon=True).start()

    def _done_update(self, message: str, changed: bool) -> None:
        self._set_note(message, 10)
        if changed and messagebox.askyesno(
                "Cinder update", f"{message}. Restart the virtual device now?",
                parent=self.root):
            self.restart_app(managed=True)

    def install_folder(self) -> None:
        folder = filedialog.askdirectory(parent=self.root,
                                         title="Select a Cinder source folder")
        if not folder:
            return
        try:
            path = self.manager.install_folder(Path(folder), Path(folder).name)
        except Exception as exc:
            messagebox.showerror("Install Cinder folder", str(exc),
                                 parent=self.root)
            return
        if messagebox.askyesno("Cinder firmware",
                               f"Activated {path.name}. Restart now?",
                               parent=self.root):
            self.restart_app(managed=True)

    def install_tarball(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root, title="Select a Cinder source tarball",
            filetypes=[("Tarballs", "*.tar.gz *.tgz *.tar.xz *.tar"),
                       ("All", "*")])
        if not path:
            return
        try:
            target = self.manager.install_tarball(Path(path), Path(path).stem)
        except Exception as exc:
            messagebox.showerror("Install Cinder tarball", str(exc),
                                 parent=self.root)
            return
        if messagebox.askyesno("Cinder firmware",
                               f"Activated {target.name}. Restart now?",
                               parent=self.root):
            self.restart_app(managed=True)

    def add_image_slot(self) -> None:
        image = filedialog.askopenfilename(
            parent=self.root, title="Select a firmware/OS image",
            filetypes=[("Disk images", "*.img *.raw *.qcow2 *.bin"),
                       ("All", "*")])
        if not image:
            return
        name = simpledialog.askstring(
            "Firmware slot", "Slot name", initialvalue=Path(image).stem,
            parent=self.root)
        if not name:
            return
        arch = simpledialog.askstring(
            "Firmware slot", "Architecture (x86_64, aarch64, riscv64, arm, xtensa)",
            initialvalue="x86_64", parent=self.root)
        if not arch:
            return
        memory = simpledialog.askinteger(
            "Firmware slot", "Memory MiB", initialvalue=2048,
            minvalue=256, maxvalue=65536, parent=self.root)
        try:
            self.manager.add_slot({
                "name": name, "kind": "image", "image": image,
                "arch": arch.strip(), "memory": int(memory or 2048),
            })
        except Exception as exc:
            messagebox.showerror("Add image slot", str(exc), parent=self.root)
            return
        self._set_note(f"image slot {name} added")

    def add_command_slot(self) -> None:
        name = simpledialog.askstring("Firmware slot", "Slot name",
                                      parent=self.root)
        if not name:
            return
        command = simpledialog.askstring(
            "Firmware slot", "Emulator/command (shell-style)",
            initialvalue="qemu-system-xtensa -machine esp32s3 -nographic",
            parent=self.root)
        if not command:
            return
        try:
            self.manager.add_slot({"name": name, "kind": "command",
                                   "command": command})
        except Exception as exc:
            messagebox.showerror("Add command slot", str(exc), parent=self.root)
            return
        self._set_note(f"command slot {name} added")

    def toggle_host_radio(self) -> None:
        if messagebox.askyesno(
                "Host radio",
                "Restart with host Wi-Fi/Bluetooth/radio hardware?\n\n"
                "Monitor mode and Bluetooth may need root or "
                "CAP_NET_ADMIN.",
                parent=self.root):
            self.restart_app(host_radio=not self.host_radio)

    def toggle_active(self) -> None:
        if self.lab_mode and not messagebox.askyesno(
                "Allow active actions",
                "Active actions can transmit and change host hardware. "
                "Only continue on an isolated, authorized test host.",
                parent=self.root):
            return
        self.restart_app(allow_active=self.lab_mode)

    def restart_app(self, host_radio: bool | None = None,
                    allow_active: bool | None = None,
                    managed: bool = False) -> None:
        args = list(self.base_args)
        if managed:
            args = _strip_option(args, "--cinder-root")
        target_radio = self.host_radio if host_radio is None else host_radio
        target_active = (not self.lab_mode) if allow_active is None else allow_active
        args = _strip_option(args, "--host-radio")
        args = _strip_option(args, "--allow-active")
        if target_radio:
            args.append("--host-radio")
        if target_active:
            args.append("--allow-active")
        self.device.stop()
        self.root.destroy()
        _spawn(args)
        raise SystemExit(0)

    def quit(self) -> None:
        self.device.stop()
        self.root.destroy()
