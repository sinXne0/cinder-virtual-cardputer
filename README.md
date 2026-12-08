# CINDER Virtual CardputerZero

A managed virtual CardputerZero for people who do not have the hardware, and
for contributors who want to develop and review Cinder on a desktop.

It runs the **real Cinder application** in a desktop window, keeps Cinder in a
private virtual-device root, can **OTA-update Cinder** from the release feed, and
can install or switch Cinder builds and external firmware slots.

![CINDER in the virtual CardputerZero window](docs/screenshot.png)

## What works

- The real Cinder UI, keyboard, settings, themes, logs, Payload Hub, payload
  browser and payload **Dry run**.
- **Cinder OTA updates** into the virtual device — no writes to `/opt/cinder`,
  no systemd units and no host framebuffer.
- **Firmware slots:** install a Cinder release, a local Cinder source folder or
  a source tarball, activate it, and roll back.
- **Host radio mode:** Cinder can use the host's Wi-Fi, Bluetooth and radio
  adapters instead of simulated data when the host has them.
- **Radio diagnostics:** shows detected Wi-Fi interfaces, monitor-mode support,
  Bluetooth, required tools and QEMU binaries, so it is obvious why a feature is
  unavailable.
- **External firmware slots:** launch a user-supplied OS/firmware image with
  QEMU, or an arbitrary emulator command (for example an ESP32/QEMU command).
- Screenshots for PRs and a per-user data directory.

## What is not hardware emulation

This project does not pretend to be a cycle-accurate CardputerZero. There is no
software substitute for a real radio. The practical way to get the full
experience is **host hardware passthrough**: the virtual device runs Cinder
natively and uses the adapters attached to your computer.

- **Wi-Fi monitor mode** needs a monitor-capable USB Wi-Fi adapter. The internal
  laptop Wi-Fi chip usually cannot monitor. Monitor mode also needs root or
  `CAP_NET_ADMIN`; run the virtual device with `sudo -E` when required.
- **Bluetooth** uses the host BlueZ adapter. `btmon`/`btmgmt` may need root.
- **Actual radio / SDR** works when the host has the adapter and the normal
  Cinder dependencies installed.
- **IR and GPIO** remain simulated in virtual mode. They need real Linux
  devices (`/dev/lirc*`, `/dev/gpiochip*`) that a laptop normally does not have.
- **External images** are user-supplied. QEMU can boot many Linux images, but
  CardputerZero-specific peripherals are not automatically emulated. An ESP32
  firmware slot is possible with an Espressif QEMU command, but it is not the
  same device as this Linux CardputerZero.

For users without hardware, every screen still works against simulated radio
fixtures. For users with a USB adapter, host radio mode is the full experience.

## Requirements

- Python 3.9+
- Pillow
- Tkinter
- Optional for host radio: the normal Cinder radio tools
  (`iw`, `nmcli`, `aircrack-ng`, `hostapd`, `dnsmasq`, `btmon`, and so on)
- Optional for image slots: QEMU (`qemu-system-x86_64`,
  `qemu-system-aarch64`, `qemu-system-riscv64`, or a custom emulator)

Debian/Kali/Ubuntu:

```sh
sudo apt install python3-tk python3-pil
```

macOS: use the official Python build and `python -m pip install pillow`.
Windows is not supported yet because Cinder uses POSIX modules such as `pwd`
and `fcntl`.

## Install and run

```sh
git clone https://github.com/sinXne0/cinder-virtual-cardputer.git
cd cinder-virtual-cardputer
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
python -m cinder_virtual
```

On first run there is no Cinder firmware. The first-run window can:

- download and install the current Cinder release from the feed;
- use a local Cinder source checkout;
- use a Cinder source tarball.

Everything lives under a per-user data directory:

- Linux: `~/.local/share/cinder-virtual-cardputer`
- macOS: `~/Library/Application Support/cinder-virtual-cardputer`

Cinder's own settings, logs and user payloads live in `cinder-data/`, so an OTA
update never removes them.

### Development against a checkout

```sh
python -m cinder_virtual --cinder-root /path/to/cinder
```

This runs the working tree directly. OTA updates still install into the managed
runtime; restarting after an update drops the `--cinder-root` override.

### Host radio

```sh
# Use the host's Wi-Fi/Bluetooth/radio adapters, but keep active actions blocked.
python -m cinder_virtual --host-radio

# Full active testing on an isolated, authorized host.
sudo -E python -m cinder_virtual --host-radio --allow-active
```

Without `--host-radio`, the virtual device uses Cinder's simulated Wi-Fi,
Recon and radio fixtures. IR and GPIO stay simulated either way.

## Firmware and OTA

The **Device → Firmware manager** window manages:

- installed Cinder releases and custom Cinder builds;
- activation and rollback;
- Cinder OTA checks and installs;
- image and command firmware slots.

**Device → Check / install Cinder update** checks the release feed, downloads
the tarball, verifies its SHA-256, safely extracts it into the virtual runtime,
and asks to restart. The previous root is kept for rollback. Cinder data is
untouched.

The update feed defaults to:

```
https://sinXne0.github.io/cinder-field-console
```

Use `--feed` for another feed or a full `version.json` URL.

### External firmware slots

An **image** slot wraps a user-supplied image in QEMU:

- choose an image (`.img`, `.raw`, `.qcow2`, `.bin`);
- choose an architecture (`x86_64`, `aarch64`, `riscv64`, `arm`, `xtensa`);
- choose memory and optional extra QEMU arguments.

A **command** slot runs any emulator command you provide, which is how to bring
an ESP32/other firmware workflow that this project does not implement. The
project does not guarantee that a random CardputerZero image will boot with
working panel, keyboard or radio hardware inside QEMU.

## Safety

- Active radio and host-changing actions are blocked by default. Every such
  action goes through Cinder's `require_active` gate.
- `--allow-active` removes that gate. Use it only on an isolated host you are
  authorized to change.
- Host radio mode may use real adapters and real traffic. It does not make an
  unauthorized target authorized.
- External image/command slots run user-supplied software. Treat them like any
  other downloaded program.

## Controls

| Key | Action |
|---|---|
| Arrows / `Z X C F` | move in menus |
| `Enter` | open, run or confirm |
| `Esc` | back to previous screen |
| `Tab` | next field or dialog choice |
| `/` | filter the current list |
| `F1` / `HELP` | key help |
| `Alt + Z/X/C/F` | cursor movement in text fields |
| `Ctrl+Q` | quit |
| `F12` | save a screenshot |

Screenshots go to `screenshots/` under the data directory.

## Development

```sh
python -m pytest
python -m ruff check --select F,E9 cinder_virtual tests
```

The project is intentionally separate from Cinder. It downloads or points at a
Cinder root and never modifies the host `/opt/cinder` tree. Cinder changes made
in a checkout appear immediately with `--cinder-root`.

## Relationship to Cinder

Cinder remains the field-console application. This repository is the virtual
device, firmware/update manager and desktop shell. Cinder's MIT licence applies
to Cinder itself; this project is MIT too.
