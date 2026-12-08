# Firmware and OTA

The virtual device keeps every Cinder root under:

```
<data>/runtime/
  versions/<version>/     Cinder releases from the OTA feed
  custom/<name>/          custom Cinder source builds
  slots/<name>.json       external image/command slots
  state.json              active root and rollback history
```

Cinder user data is separate:

```
<data>/cinder-data/       settings.json, logs, payloads, cache
```

OTA never touches `cinder-data/`.

## Cinder OTA

**Device → Check / install Cinder update** or **Firmware → Install update**:

1. fetch `version.json` from the configured feed;
2. compare it with the active Cinder version;
3. download the artifact;
4. verify the SHA-256 from the feed;
5. safely extract it into `runtime/versions/<version>/`;
6. verify `cinder/version.py` matches the feed;
7. activate the new root and offer a restart.

The previous active root is kept in rollback history. **Firmware → Rollback**
restores it.

The virtual device never writes to `/opt/cinder` and never installs systemd
units.

### Custom feeds

```sh
python -m cinder_virtual --feed https://example.test/cinder
python -m cinder_virtual --feed https://example.test/cinder/version.json
```

## Custom Cinder builds

**Firmware → Folder…** copies a Cinder source tree into
`runtime/custom/<name>/` and activates it. **Firmware → Tarball…** does the same
from a `.tar.gz`, `.tar.xz` or `.tar` file.

A valid root contains:

```
cinder/app.py
cinder/version.py
payloads/
```

The installer refuses path traversal, symlinks and special files in tarballs.

## External firmware slots

The project cannot genuinely emulate every CardputerZero peripheral. External
slots let you bring your own image and emulator instead of pretending.

### Image slot

```json
{
  "name": "cardputer-linux",
  "kind": "image",
  "image": "/path/to/cardputer-zero.img",
  "arch": "aarch64",
  "memory": 2048,
  "extra_args": []
}
```

The launcher uses:

- `qemu-system-<arch>` unless `emulator` is set;
- `-M` from the slot or a sane default (`virt`/`q35`);
- a raw virtio drive;
- a GTK display and virtio keyboard;
- a serial log under `<data>/logs/`.

Full disk images may need extra QEMU arguments (firmware, boot order, USB
passthrough for a Wi-Fi adapter, and so on). Pass them through `extra_args` or
use a command slot.

### Command slot

```json
{
  "name": "esp32",
  "kind": "command",
  "command": ["qemu-system-xtensa", "-machine", "esp32s3", "-nographic"]
}
```

Use this for Espressif QEMU, a custom CardputerZero emulator, or any other
firmware workflow. The project runs the command and logs its output under
`<data>/logs/`.

## Real radio hardware

The practical path to a full radio experience is **host radio mode**:

```sh
python -m cinder_virtual --host-radio
```

Cinder then uses the host's `iw`/`nmcli`/BlueZ/radio stack instead of simulated
fixtures. Requirements:

- a monitor-capable USB Wi-Fi adapter for monitor mode and full Recon;
- root or `CAP_NET_ADMIN` for monitor interfaces and `btmon`;
- the normal Cinder tools (`aircrack-ng`, `hostapd`, `dnsmasq`, etc.).

Active actions stay blocked unless you also pass `--allow-active`. Use that only
on an isolated host you are authorized to test.

IR and GPIO remain simulated because laptops normally have neither `/dev/lirc*`
nor a Cardputer GPIO header. USB IR hardware or a GPIO-capable host can be
supported later without changing the virtual-device model.

## Safety limits

- No software can make a non-monitor adapter monitor.
- QEMU does not magically provide CardputerZero's panel, keyboard or radio.
- A running image slot is arbitrary user-supplied code. Treat it accordingly.
- OTA feed integrity relies on HTTPS plus the feed's SHA-256. A future release
  can add a signed feed manifest.
