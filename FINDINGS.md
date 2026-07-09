# Dell G7 7590 — RGB Keyboard Backlight on Linux

Goal: control the 4-zone RGB keyboard backlight of a Dell G7 7590 (2019) under Linux
(Ubuntu 22.04, kernel 6.8).

## Hardware discovery

### The controller is a USB HID device (AlienFX family)

```
Bus 001 Device 007: ID 187c:0550 Alienware Corporation LED controller
```

- `HID_NAME=Alienware AW-ELC`, exposed as `/dev/hidraw4` (root-only by default).
- Single HID interface, interrupt IN/OUT endpoints, `wMaxPacketSize = 33 bytes`.
  This is the "AW-ELC" (Alienware Embedded LED Controller), the same controller
  used by Alienware m15/m17 and Dell G5 5590 / G7 7590 4-zone RGB keyboards.
  On Windows it is driven by Alienware Command Center (AlienFX).

### Kernel WMI driver exists but is not the RGB keyboard

The `alienware_wmi` module is loaded and exposes:

- `/sys/class/leds/alienware::global_brightness` (max_brightness = 15, current 15)
- `/sys/devices/platform/alienware-wmi/rgb_zones/lighting_control_state`
  (`booting [running] suspend`)
- `/sys/devices/platform/alienware-wmi/rgb_zones/zone00`, `zone01`
  (both read `red: 0, green: 0, blue: 0`)

Only 2 zones are exposed there, while the G7 7590 RGB keyboard has 4 zones and is
attached over USB (AW-ELC), so the WMI path is not the primary control interface
for the keyboard. (To be verified whether it has any effect at all.)

### Software present on the system

- OpenRGB: not installed.
- Python: `pyusb` available, `hid`/`hidapi` module not installed.
  Note: `/dev/hidrawN` can be driven with plain `open()`/`write()` — no library
  strictly needed for HID output reports.

## Protocol (AW-ELC / "AlienFX API v5")

Sources (all cross-checked, byte sequences agree):

- OpenRGB `Controllers/AlienwareController/` — registers `187c:0550`/`0551` as
  **"Dell G Series LED Controller"**.
  <https://gitlab.com/CalcProgrammer1/OpenRGB/-/tree/master/Controllers/AlienwareController>
- `cemkaya-mpi/Dell-G-Series-Controller` (Python/pyusb, targets this exact laptop family)
  <https://github.com/cemkaya-mpi/Dell-G-Series-Controller> (`elc.py`, `elc_constants.py`, `awelc.py`)
- T-Troll/alienfx-tools wiki (protocol "APIv5") and its `devices.csv` zone mappings.

### Transport

- 33-byte packets; payload always starts with `0x03`, followed by a command byte.
- OpenRGB sends them as **HID feature reports** (SET_REPORT, `wValue=0x0300`) and
  reads replies with GET_REPORT; the Python project uses control-transfer
  **output reports** (`wValue=0x0200`). The controller accepts both.
- Via `/dev/hidrawN` no library is needed: `HIDIOCSFEATURE`/`HIDIOCGFEATURE`
  ioctls with a 34-byte buffer (leading `0x00` = unnumbered report ID).
- Timing matters: ~60 ms between packets, ~1 s after "finish" commands
  (the controller crashes/ignores if spammed — OpenRGB comments).

### Commands (byte 1 of payload)

| Cmd    | Meaning                                                   |
|--------|-----------------------------------------------------------|
| `0x20` | Query: sub `0x00` firmware, `0x01` status, `0x02` platform/config, `0x03` animation count |
| `0x21` | User animation: sub16 `0x0001` new, `0x0002` finish+save, `0x0003` finish+play, `0x0004` remove, `0x0005` play, `0x0006` set default, `0x0007` set startup |
| `0x23` | Select zones: `03 23 01 <n:16> <zone bytes…>`             |
| `0x24` | Add action(s), up to 3 per packet: `03 24` + per action `mode dur:16 tempo:16 R G B` (mode: 0 color, 1 pulse, 2 morph) |
| `0x26` | Dim: `03 26 <percent> <n:16> <zone bytes…>` (0 = bright, 100 = off) |
| `0x27` | Direct color: `03 27 R G B <n:16> <zone bytes…>` (volatile, instant) |
| `0x28` | Reset                                                     |

### Setting a solid color (e.g. zone 0 red)

```
03 21 00 01 ff ff 00 00   # new user animation, volatile slot 0xFFFF
03 23 01 00 01 00         # select 1 zone: zone 0
03 24 00 07 d0 00 fa ff 00 00   # action: mode=color dur=2000ms tempo=0xFA RGB=ff0000
03 21 00 03 ff ff 00 00   # finish + play
```

(all packets zero-padded to 33 bytes)

### Zones (G7 7590)

`0` = keyboard left, `1` = middle, `2` = right, `3` = numpad.
The device reports its zone count via query `0x20 0x02` (payload byte 5;
bytes 3-4 are the platform ID).

### Persistence model

The controller stores animations in flash under **power-state slot IDs** and
plays them by itself depending on power state (this is why the lights work in
BIOS/boot without any OS driver):

| Slot   | State            |
|--------|------------------|
| `0x5B` | AC, sleep        |
| `0x5C` | AC, charged      |
| `0x5D` | AC, charging     |
| `0x5E` | DC, sleep        |
| `0x5F` | DC, on           |
| `0x60` | DC, battery low  |
| `0x61` | post-boot default|
| `0xFFFF` | volatile "running" slot (not saved) |

To persist: `remove(slot)` → `new(slot)` → select/actions → `finish+save(slot)`
→ `set default(slot)`, for each power slot of interest.

## Result — verified on hardware

Implemented in [`g7kbd.py`](g7kbd.py) (stdlib-only Python). Dry-run output was
verified byte-for-byte against the documented sequences, then confirmed working
on the real G7 7590:

- `status` query answers: firmware **1.0.11**, platform ID **0x0601**, **4 zones**.
- Zone mapping confirmed visually: 0 = left (red), 1 = middle (green),
  2 = right (blue), 3 = numpad (white) — all four lit simultaneously.
- Notably, sending four *separate* volatile animations (one per zone, in
  sequence) does **not** blank the zones set by the previous ones — each zone
  keeps its last state. So per-zone updates don't require rebuilding a full
  4-zone animation.
- Access without root works via
  [`60-dellg7-keyboard-lights.rules`](60-dellg7-keyboard-lights.rules)
  (`uaccess` ACL + `plugdev` group), installed to `/etc/udev/rules.d/`.
- Platform 0x0601 is not in OpenRGB's zone-count quirks table and indeed needs
  no quirk — the device reports its zone count correctly.
