# DellG7KeyboardLights

Control the 4-zone RGB keyboard backlight of the Dell G7 7590 (and other Dell
G-series laptops with the Alienware AW-ELC controller, USB `187c:0550`/`0551`)
on Linux. No Alienware Command Center, no dependencies — a single Python 3
script talking HID feature reports through `/dev/hidraw`.

## Setup (one time)

Install the udev rule so the controller is accessible without root:

```bash
sudo cp 60-dellg7-keyboard-lights.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger
```

Then log out/in is NOT required — `udevadm trigger` applies the ACL immediately.

## Usage

```bash
./g7kbd.py status                 # firmware version, platform id, zone count
./g7kbd.py solid ff6600           # all zones solid orange
./g7kbd.py solid red -z 0,3       # zones 0 and 3 red (names or RRGGBB hex)
./g7kbd.py morph ff0000 0000ff    # morph between red and blue
./g7kbd.py pulse 00ff00           # pulse green
./g7kbd.py breathe purple         # fade purple in and out
./g7kbd.py rainbow                # rainbow wave (phase-shifted across zones)
./g7kbd.py spectrum               # all zones cycle the rainbow together
./g7kbd.py dim 50                 # dim to 50% (0 = full brightness, 100 = off)
./g7kbd.py off                    # everything off
```

Zones on the G7 7590: `0` = left, `1` = middle, `2` = right, `3` = numpad.

Settings applied this way are volatile (lost on reboot/suspend). Add `--save`
to write them into the controller's flash as the power-on default — it then
persists with no software needed, and the keyboard turns off during sleep.
Use `--save` sparingly: it writes flash memory on every invocation.

`--dry-run -v` prints the raw packets without touching the hardware.

## How it works

See [FINDINGS.md](FINDINGS.md) for the full investigation and the byte-level
protocol documentation ("AlienFX API v5" / AW-ELC).
