# g7kbd — Dell G-series RGB keyboard backlight control for Linux

Control the 4-zone RGB keyboard backlight of Dell G-series laptops (Dell G7
7590, G5 5590 and other models with the Alienware AW-ELC USB LED controller,
`187c:0550`/`0551`) on Linux.

No Alienware Command Center, no daemons, no dependencies: a single Python 3
script (stdlib only) that talks to the controller directly over HID, plus an
optional systemd service that applies your chosen look at boot and after
suspend/resume.

```bash
g7kbd solid ff6600           # all zones solid orange
g7kbd solid red -z 0,3       # zones 0 and 3 red (color names or RRGGBB hex)
g7kbd morph ff0000 0000ff    # morph between red and blue
g7kbd pulse 00ff00           # pulse green
g7kbd breathe purple         # fade purple in and out
g7kbd rainbow                # rainbow wave, phase-shifted across zones
g7kbd spectrum               # all zones cycle the rainbow together
g7kbd dim 50                 # dim to 50% (0 = full brightness, 100 = off)
g7kbd off                    # everything off
g7kbd status                 # firmware version, platform id, zone count
```

Zones: `0` = left, `1` = middle, `2` = right, `3` = numpad.

## Is my laptop supported?

Run `lsusb | grep 187c`. If you see `187c:0550` (or `187c:0551`)
`Alienware Corporation LED controller`, yes. This is the controller used by
Dell G-series laptops with the optional 4-zone RGB keyboard (and by some
Alienware models, which may expose a different zone layout — `g7kbd status`
shows how many zones yours reports).

## Install

```bash
git clone https://github.com/ricardodeazambuja/DellG7KeyboardLights.git
cd DellG7KeyboardLights
sudo ./install.sh
```

This installs:

- `/usr/local/bin/g7kbd` — the CLI
- `/etc/udev/rules.d/60-dellg7-keyboard-lights.rules` — lets your user talk to
  the controller without root
- `g7kbd.service` + `g7kbd-resume.service` — apply the look configured in
  `/etc/g7kbd.conf` at boot and re-apply it after suspend/resume
- `/etc/g7kbd.conf` — the boot/resume configuration (kept on reinstall)

Edit `/etc/g7kbd.conf` and run `sudo systemctl restart g7kbd` to change the
persistent look. Ad-hoc changes need no root at all: just run `g7kbd ...`.

To try it without installing anything: `sudo ./g7kbd.py rainbow`.

To remove: `sudo ./uninstall.sh`.

## Persistence without any software: `--save`

The controller has its own flash memory and plays stored animations by itself
depending on power state (that's why the lights work in the BIOS before any OS
loads). `g7kbd --save <effect>` writes your effect into those slots as the
power-on default — it then persists with zero software installed, and the
keyboard turns off during sleep. Flash has limited write cycles, so use
`--save` for "set and forget", not in scripts. The systemd service is the
wear-free alternative and is what `install.sh` sets up.

## Troubleshooting

- **"Permission denied"** — the udev rule isn't active yet. Re-run
  `sudo udevadm control --reload-rules && sudo udevadm trigger`, or check that
  your user is logged in locally (the rule grants access via a logind ACL,
  with the `plugdev` group as fallback).
- **"controller not found"** — check `lsusb | grep 187c`. Laptops with the
  plain blue/white backlight (non-RGB SKUs) don't have this USB controller
  and are not supported by this tool.
- **Lights revert after suspend** — expected for ad-hoc (volatile) settings;
  the `g7kbd-resume.service` re-applies `/etc/g7kbd.conf`. Use `--save` if you
  want the controller itself to remember.
- **Controller stops responding** — it dislikes being flooded with commands
  (the tool paces itself). `g7kbd reset` or a reboot recovers it.
- Debugging: `g7kbd -v ...` prints every packet sent/received;
  `g7kbd --dry-run ...` prints packets without touching the hardware.

## How it works

The AW-ELC speaks a small command protocol ("AlienFX API v5") over 33-byte HID
feature reports. `g7kbd` builds "user animations" — per-zone lists of
color/pulse/morph actions — exactly like Alienware Command Center does on
Windows. The full reverse-engineering notes and byte-level protocol
documentation are in [FINDINGS.md](FINDINGS.md).

## Credits

Protocol knowledge builds on the work of:

- [OpenRGB](https://gitlab.com/CalcProgrammer1/OpenRGB) — `AlienwareController`
- [cemkaya-mpi/Dell-G-Series-Controller](https://github.com/cemkaya-mpi/Dell-G-Series-Controller)
- [T-Troll/alienfx-tools](https://github.com/T-Troll/alienfx-tools)

## License

[AGPL-3.0-or-later](LICENSE). Copyright (C) 2026 Ricardo de Azambuja.
