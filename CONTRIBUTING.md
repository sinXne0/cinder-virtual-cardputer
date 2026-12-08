# Contributing

Thanks for helping with the virtual CardputerZero.

## Development

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[test]"
python -m pytest
python -m ruff check --select F,E9 cinder_virtual tests
```

Use a local Cinder checkout while developing:

```sh
python -m cinder_virtual --cinder-root /path/to/cinder
```

## Pull requests

- Keep host-changing behavior behind `require_active` and the virtual-device
  lab guard.
- Do not commit firmware images, runtime roots, downloads, logs, screenshots or
  user data.
- Add tests for install/OTA, key handling or launch-command changes.
- Explain any new emulator/QEMU requirement and what is actually emulated.

## Security

The virtual device can run real host radio tools and user-supplied firmware
images. Do not weaken the default active-action block or download/extract
checks.
