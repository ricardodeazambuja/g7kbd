# Investigation notes — how the keyboard was reverse-engineered

Goal: control the 4-zone RGB keyboard backlight of a Dell G7 7590 (2019) under
Linux (Ubuntu 22.04, kernel 6.8). These are the raw findings that led to
`g7kbd`; the resulting protocol documentation lives in [protocol.md](protocol.md).

## Hardware discovery

### The controller is a USB HID device (AlienFX family)

```
Bus 001 Device 007: ID 187c:0550 Alienware Corporation LED controller
```

- `HID_NAME=Alienware AW-ELC`, exposed as `/dev/hidraw4` (root-only by default —
  which is why nothing could control the lights out of the box).
- Single HID interface, interrupt IN/OUT endpoints, `wMaxPacketSize = 33 bytes`.
  This is the "AW-ELC" (Alienware Embedded LED Controller), also used by
  Alienware m-series and Dell G5 5590 / G7 7590 4-zone RGB keyboards.
  On Windows it is driven by Alienware Command Center (AlienFX).

### Dead ends checked first

- The `alienware_wmi` kernel module loads and exposes
  `/sys/class/leds/alienware::global_brightness` and
  `/sys/devices/platform/alienware-wmi/rgb_zones/` — but only 2 zones, and it
  does not drive this keyboard (the RGB keyboard hangs off USB, not WMI).
- No `kbd_backlight` LED class device exists for this keyboard.
- OpenRGB was not installed, but its source turned out to be the best protocol
  documentation: it registers `187c:0550`/`0551` as **"Dell G Series LED
  Controller"** in `Controllers/AlienwareController/`.

## Hardware verification (G7 7590)

- `status` query answers: firmware **1.0.11**, platform ID **0x0601**,
  **4 zones**, raw firmware reply `03 20 00 01 00 0b …`.
- Zone mapping confirmed visually: 0 = left (red), 1 = middle (green),
  2 = right (blue), 3 = numpad (white), all lit simultaneously.
- Sending four *separate* volatile animations (one per zone, in sequence) does
  **not** blank the zones set by the previous ones — each zone keeps its last
  state, so per-zone updates don't require rebuilding a full 4-zone animation.
- Platform 0x0601 is not in OpenRGB's zone-count quirks table and needs no
  quirk — the device reports its zone count correctly.
- Non-root access works with a udev rule granting `uaccess` + `plugdev`
  (see [advanced.md](advanced.md)).
- The pacing OpenRGB uses (60 ms between packets, 1 s after "finish") was kept
  and no controller lock-ups were observed.

## Fn+F10 hotkey (verified)

- The keyboard-backlight key (Fn+F10) emits AT scancode `0x69` on
  `AT Translated Set 2 keyboard`, which stock Linux drops as
  "Unknown key pressed" (visible in the kernel log).
- A hwdb entry (`evdev:atkbd:dmi:…svnDellInc.:pnG77590*`,
  `KEYBOARD_KEY_69=kbdillumtoggle`) makes it deliver `KEY_KBDILLUMTOGGLE`.
- Verified end-to-end on the G7 7590: `g7kbd-hotkeyd` receives the key and
  cycles the AW-ELC dim level 0% → 50% → 100% (off) → 0% on successive
  presses, matching the AWCC behavior on Windows.
- The desktop environment does not interfere (GNOME only reacts to
  `KEY_KBDILLUMTOGGLE` when a `kbd_backlight` LED class device exists,
  which this keyboard doesn't have).

## Environment notes

- Python `hid`/`hidapi` modules were not installed, and aren't needed:
  `/dev/hidrawN` + `HIDIOCSFEATURE`/`HIDIOCGFEATURE` ioctls (stdlib `fcntl`)
  are enough.
- The controller state cannot be read back (OpenRGB comments agree), so tools
  must track desired state themselves; `g7kbd` is stateless by design and
  simply (re)applies what you ask.
