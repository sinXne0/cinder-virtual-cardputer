# Changelog

## 0.1.0 — 2026-12-07

### Added

- Managed virtual CardputerZero window running the real Cinder application.
- First-run installer for Cinder releases, local checkouts and source tarballs.
- Cinder OTA updates inside the virtual device, with checksum verification,
  safe extraction, activation and rollback.
- Firmware slots for local Cinder builds and external image/command firmware
  launched through QEMU or a user-supplied emulator.
- Host radio mode: real Wi-Fi/Bluetooth/radio adapters with a simulated display
  and keyboard.
- Active-action lab guard, screenshots, key help and a per-user data directory.
- Tests for key mapping, firmware roots, safe extraction, OTA installs, slots
  and QEMU command construction.
