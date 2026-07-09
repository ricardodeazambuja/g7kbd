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

## Protocol notes (AW-ELC / "AlienFX API v5")

_(research in progress — to be filled in)_

## Plan

1. Document the AW-ELC byte-level protocol (T-Troll/alienfx-tools wiki, OpenRGB source).
2. Write a small dependency-free Python CLI that sets zone colors via `/dev/hidraw`.
3. Add a udev rule so the device is user-accessible without root.
4. Test on real hardware, iterate, document the working byte sequences.
