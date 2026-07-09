# g7kbd — Dell G-series RGB keyboard backlight control for Linux

Control the 4-zone RGB keyboard backlight of Dell G-series laptops (Dell G7
7590, G5 5590 and other models with the Alienware AW-ELC USB LED controller,
`187c:0550`/`0551`) on Linux.

No Alienware Command Center, no dependencies: a single Python 3 script
(stdlib only) that finds the controller automatically and talks to it
directly over HID, plus an optional systemd service that applies your chosen
look at boot and after suspend/resume.

## Quick start

```bash
g7kbd red                    # whole keyboard red (names or RRGGBB hex)
g7kbd ff6600                 # whole keyboard orange
g7kbd red green blue white   # one color per zone: left, middle, right, numpad
g7kbd rainbow                # rainbow wave
g7kbd dim 50                 # brightness (0 = full, 100 = off)
g7kbd off                    # everything off
g7kbd status                 # firmware, platform id, zone count
```

Zones can be named: `g7kbd numpad=pulse:red kb=white` sets the numpad pulsing
red and the rest of the keyboard white. Effects: `color`, `pulse`, `morph`,
`breathe`, `spectrum`, `rainbow`, `off` — see
[docs/advanced.md](docs/advanced.md) for the full syntax, action chaining,
timing control, flash slots and the Python API.

## Is my laptop supported?

Run `lsusb | grep 187c`. If you see `187c:0550` (or `0551`)
`Alienware Corporation LED controller`, yes. This controller ships with the
optional 4-zone RGB keyboard on Dell G-series laptops (and some Alienware
models, which may expose a different zone count — `g7kbd status` tells you).
Laptops with the plain single-color backlight don't have it.

## Install

```bash
git clone https://github.com/ricardodeazambuja/DellG7KeyboardLights.git
cd DellG7KeyboardLights
sudo ./install.sh
```

This installs:

- `/usr/local/bin/g7kbd` — the CLI
- `/etc/udev/rules.d/60-dellg7-keyboard-lights.rules` — lets your user talk
  to the controller without root
- `g7kbd.service` + `g7kbd-resume.service` — apply the look configured in
  `/etc/g7kbd.conf` at boot and re-apply it after suspend/resume
- `/etc/g7kbd.conf` — the boot/resume configuration (kept on reinstall)
- **Fn+F10 support**: a hwdb entry mapping the (otherwise dead) keyboard
  backlight key plus `g7kbd-hotkey.service`, which makes Fn+F10 cycle the
  brightness — 100% → 50% → off → 100% — like on Windows

Edit `/etc/g7kbd.conf` and run `sudo systemctl restart g7kbd` to change the
persistent look. Ad-hoc changes need no root at all: just run `g7kbd ...`.

To try without installing anything: `sudo ./g7kbd.py rainbow`.
To remove everything: `sudo ./uninstall.sh`.

### Persistence without any software: `--save`

The controller has its own flash and plays stored animations by itself —
that's why the lights work in the BIOS. `g7kbd --save <spec>` writes your
effect there as the power-on default: it persists with zero software
installed and the keyboard turns off during sleep. Flash has limited write
cycles, so use it for "set and forget" (the systemd service is the wear-free
alternative). Details in [docs/advanced.md](docs/advanced.md).

## Troubleshooting

- **"Permission denied"** — the udev rule isn't active yet:
  `sudo udevadm control --reload-rules && sudo udevadm trigger`. On setups
  without a local graphical login, add yourself to `plugdev`
  (`sudo usermod -aG plugdev $USER`, then re-login).
- **"controller not found"** — check `lsusb | grep 187c` (see "Is my laptop
  supported?").
- **Lights revert after suspend** — expected for ad-hoc settings; the
  installed `g7kbd-resume.service` re-applies `/etc/g7kbd.conf`, or use
  `--save`.
- **Controller stops responding** — it dislikes being flooded with commands
  (the tool paces itself); `g7kbd reset` or a reboot recovers it.
- Debugging: `g7kbd -v ...` prints every packet; `g7kbd --dry-run ...`
  prints without touching the hardware.

## Documentation

- [docs/advanced.md](docs/advanced.md) — full CLI grammar, effect chaining,
  flash slots, raw protocol access, Python API, udev details.
- [docs/protocol.md](docs/protocol.md) — the AW-ELC byte-level protocol
  ("AlienFX API v5"): commands, animations, power-state slots.
- [docs/findings.md](docs/findings.md) — the reverse-engineering notes from
  the original investigation on a G7 7590.

## License

[AGPL-3.0-or-later](LICENSE). Copyright (C) 2026 Ricardo de Azambuja.

## Acknowledgements

This tool stands on the protocol work of other open-source projects:

- **[OpenRGB](https://gitlab.com/CalcProgrammer1/OpenRGB)** — its
  `AlienwareController` implementation (GPL-2.0) is the most complete public
  documentation of the AW-ELC command set, including the command/query byte
  values, action packing and timing constraints.
- **[Dell-G-Series-Controller](https://github.com/cemkaya-mpi/Dell-G-Series-Controller)**
  by cemkaya-mpi — a PyQt tool for the same laptops; its `elc.py`/
  `elc_constants.py` revealed the power-state animation slots used for
  flash persistence.
- **[alienfx-tools](https://github.com/T-Troll/alienfx-tools)** by T-Troll —
  Windows AlienFX/AWCC replacement whose wiki and `devices.csv` document the
  protocol family ("APIv5") and per-model zone layouts.

No code was copied from these projects; g7kbd is an independent stdlib-only
implementation of the protocol they document.
