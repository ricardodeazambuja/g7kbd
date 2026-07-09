# Advanced usage

The README covers the easy path (`g7kbd red`). This page is everything else.

## The spec grammar

The default subcommand (`set`, implied) takes one or more *specs*:

```
[zone=]effect[:color[:color]][:period_ms[:tempo]][+effect…]
```

**Zones** — `0`/`left`, `1`/`middle`, `2`/`right`, `3`/`numpad`, plus two
groups: `kb` (the three keyboard zones) and `all` (default when omitted).

**Effects**

| Effect     | Colors | Example |
|------------|--------|---------|
| `color` (alias `solid`) | 1 | `left=color:ff0000` |
| `pulse`    | 1 | `numpad=pulse:red` |
| `morph`    | 2 | `all=morph:red:blue` |
| `breathe`  | 1 | `kb=breathe:purple` |
| `spectrum` | 0 | `all=spectrum` — cycle the 7 rainbow colors |
| `rainbow`  | 0 | `rainbow` — spectrum, phase-shifted per zone (wave) |
| `off`      | 0 | `numpad=off` |

A bare color is shorthand for `color:`; a bare spec without `zone=` applies to
all zones. N bare colors (`g7kbd red green blue white`) map positionally to
zones 0…N−1.

**Timing** — append numbers after the colors: first is the period in ms,
second the tempo (speed of the transition, `0x64`–`0xFA` is AWCC's range;
higher = faster). `--period`/`--tempo` set the defaults for the invocation.

```bash
g7kbd all=morph:red:blue:1500:200     # 1.5 s period, tempo 200
g7kbd --period 500 pulse:cyan         # fast pulse
```

**Chaining** — `+` concatenates actions into one looping sequence per zone
(the controller loops the whole list; ~7 actions max per zone):

```bash
g7kbd all=color:red+morph:red:blue+morph:blue:red
g7kbd kb=morph:red:orange+morph:orange:yellow+morph:yellow:red numpad=white
```

## Persistence: three levels

1. **Volatile** (default) — applied instantly, lost on suspend/reboot.
2. **systemd service** (`sudo ./install.sh`) — `/etc/g7kbd.conf` is applied at
   boot and re-applied after resume. No flash wear; needs the service
   installed. `sudo systemctl restart g7kbd` applies config changes.
3. **Controller flash** (`--save`) — written into the controller's power-state
   slots; survives reboot with zero software, works even in BIOS. The
   keyboard is turned off in the sleep slots. Flash has limited write
   endurance: use for "set and forget".

### Individual flash slots: `--slot`

`--save` writes the AC-charged, AC-charging and DC-on slots (plus "off" into
the sleep slots). To program a single slot yourself — for example a red
battery-low warning — use `--slot` (takes hex or decimal):

```bash
g7kbd --slot 0x60 pulse:red          # battery low → pulse red
g7kbd --slot 0x5F dim:…              # (slots: see docs/protocol.md)
```

Slot IDs: `0x5B` AC-sleep, `0x5C` AC-charged, `0x5D` AC-charging,
`0x5E` DC-sleep, `0x5F` DC-on, `0x60` DC-low, `0x61` post-boot.

## Raw protocol access

`g7kbd raw` sends an arbitrary packet (hex bytes, zero-padded to 33) and
prints the reply — handy for exploring the protocol:

```bash
g7kbd raw 03 20 00      # query firmware → 03 20 00 01 00 0b … = 1.0.11
g7kbd raw 03 20 02      # platform id + zone count
g7kbd raw 03 26 32 00 04 00 01 02 03    # dim all 4 zones to 50%
```

`-v` prints every packet of any command; `--dry-run` prints without sending:

```bash
g7kbd -v status
g7kbd --dry-run rainbow
```

The full byte-level documentation is in [protocol.md](protocol.md).

## Python API

`g7kbd.py` is importable — the `AWELC` class exposes the whole protocol:

```python
from g7kbd import AWELC, find_device, MODE_COLOR, MODE_MORPH

with AWELC(find_device()) as dev:
    print(dev.get_info())                 # firmware, platform, zones
    dev.apply({                           # zone → list of actions
        0: [(MODE_COLOR, 2000, 0xFA, 0xFF0000)],
        3: [(MODE_MORPH, 1000, 0xFA, 0x00FF00),
            (MODE_MORPH, 1000, 0xFA, 0x0000FF)],
    })                                    # volatile; save=True / slot=0x60 also work
    dev.dim(30, [0, 1, 2, 3])
```

Low-level building blocks (`user_anim`, `select_zones`, `add_actions`,
`send_raw`, …) are all public methods; actions are
`(mode, duration_ms, tempo, rgb)` tuples.

## Multiple/odd devices

- `-d /dev/hidrawN` overrides auto-discovery.
- Alienware laptops with the same controller may report more zones
  (`g7kbd status` tells you); zone groups `kb`/`numpad` assume the 4-zone
  Dell G layout, but numeric zones always work.
- `g7kbd reset` un-wedges a controller that stopped responding.

## The Fn+F10 brightness hotkey

On these laptops Fn+F10 (keyboard-backlight key) emits AT scancode `0x69`,
which stock Linux doesn't map to anything — the press is simply dropped
(`atkbd serio0: Unknown key pressed … code 0x69` in the kernel log).
`install.sh` fixes this with two pieces:

1. `/etc/udev/hwdb.d/61-g7kbd-hotkey.hwdb` — maps scancode `0x69` to
   `KEY_KBDILLUMTOGGLE` on Dell G7 7590 / G5 5590 hardware (DMI-matched).
2. `g7kbd-hotkey.service` (`g7kbd-hotkeyd`) — a root daemon that watches the
   internal keyboard's evdev node and, on each press, cycles the dim level
   circularly: 0% → 50% → 100% (off) → 0% …

To change the cycle steps, edit `DIM_LEVELS` in
`/usr/local/bin/g7kbd-hotkeyd` and `sudo systemctl restart g7kbd-hotkey`.
Watch it live with `journalctl -fu g7kbd-hotkey`.

On a different model, find your scancode with the kernel log
(`journalctl -kf`, press the key, look for "Unknown key pressed") and adjust
the hwdb file — or, if the key already produces `KEY_KBDILLUMTOGGLE`
somewhere else (e.g. via `Dell WMI hotkeys`), point `KEYBOARD_NAME` in the
daemon at that device instead.

## udev / permissions details

The rule installs both an `uaccess` tag (systemd-logind grants an ACL to the
locally logged-in user — no group membership needed) and `plugdev` group
access as fallback for non-logind setups. Remote/SSH sessions without a local
login fall back to the group: `sudo usermod -aG plugdev $USER` + relogin.
