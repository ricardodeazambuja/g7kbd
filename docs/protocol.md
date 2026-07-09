# AW-ELC protocol reference ("AlienFX API v5")

Byte-level protocol of the Alienware AW-ELC USB LED controller
(`187c:0550`/`0551`), as used by Dell G-series 4-zone RGB keyboards.
Everything below was verified on a Dell G7 7590 (firmware 1.0.11,
platform ID `0x0601`, 4 zones) — see [findings.md](findings.md) for how.

## Transport

- USB HID device, single interface, interrupt IN/OUT endpoints,
  `wMaxPacketSize = 33`.
- Commands are 33-byte packets; the payload always starts with `0x03`,
  followed by a command byte, zero-padded to 33 bytes.
- They can be sent as **HID feature reports** (SET_REPORT, `wValue=0x0300` —
  what OpenRGB and g7kbd do) or as control-transfer **output reports**
  (`wValue=0x0200` — what Dell-G-Series-Controller does). The controller
  accepts both. Replies are read with GET_REPORT (get feature).
- On Linux, `/dev/hidrawN` + `HIDIOCSFEATURE`/`HIDIOCGFEATURE` ioctls with a
  34-byte buffer (leading `0x00` = unnumbered report ID) need no libraries.
- **Timing matters**: wait ~60 ms after each packet and ~1 s after the
  "finish" commands. The controller locks up if flooded (recover with the
  reset command or a reboot).

## Commands (byte 1 of the payload)

| Cmd    | Name         | Layout |
|--------|--------------|--------|
| `0x20` | Query        | `03 20 <sub>` — sub: `00` firmware, `01` status, `02` platform/config, `03` animation count, `04` animation by id, `05` read series |
| `0x21` | User anim    | `03 21 <sub:16> <anim:16> <duration:16>` — sub: see below |
| `0x22` | Power anim   | (used by AWCC for power-state transitions; not needed) |
| `0x23` | Select zones | `03 23 01 <n:16> <zone> <zone> …` |
| `0x24` | Add action   | `03 24` + up to 3 × `<mode> <duration:16> <tempo:16> <R> <G> <B>` |
| `0x25` | Set event    | (unclear; unused) |
| `0x26` | Dim          | `03 26 <percent> <n:16> <zone> <zone> …` — 0 = bright, 100 = off |
| `0x27` | Direct color | `03 27 <R> <G> <B> <n:16> <zone> <zone> …` — instant, volatile |
| `0x28` | Reset        | `03 28` |
| `0xFF` | Erase flash  | **danger** — wipes controller flash |

All 16-bit values are big-endian.

### `0x21` user-animation subcommands

| Sub      | Meaning |
|----------|---------|
| `0x0001` | Start new animation (into `<anim>` slot) |
| `0x0002` | Finish and **save** to flash |
| `0x0003` | Finish and **play** (volatile) |
| `0x0004` | Remove animation |
| `0x0005` | Play animation |
| `0x0006` | Set as default |
| `0x0007` | Set as startup |

### Action modes (`0x24`)

| Mode   | Meaning |
|--------|---------|
| `0x00` | Solid color |
| `0x01` | Pulse |
| `0x02` | Morph (fade toward this action's color) |

An animation is, per zone, a looping sequence of up to ~7 actions.
Effects like "breathe", "spectrum" and "rainbow" are compositions of morph
actions (e.g. color→black, or the 7 rainbow colors phase-shifted per zone).
Typical values from Alienware Command Center traces: duration 2000 ms
(`0x07D0`), tempo `0x0064`–`0x00FA`.

## Setting a solid color (zone 0 red, complete example)

```
03 21 00 01 ff ff 00 00          # new animation in volatile slot 0xFFFF
03 23 01 00 01 00                # select 1 zone: zone 0
03 24 00 07 d0 00 fa ff 00 00    # add action: color, 2000 ms, tempo 0xFA, ff0000
03 21 00 03 ff ff 00 00          # finish + play
```

(each packet zero-padded to 33 bytes)

Zones on the G7 7590: `0` left, `1` middle, `2` right, `3` numpad.
The zone count is reported by query `0x02` (payload byte 5; bytes 3–4 are the
platform ID). Empirically, a volatile animation that only touches some zones
leaves the other zones' state intact.

## Query replies

Replies are 33 bytes, starting `03 <cmd> <sub>` followed by data:

- Firmware (`03 20 00`): bytes 3–5 = major, minor, patch
  (verified reply: `03 20 00 01 00 0b …` → 1.0.11).
- Platform/config (`03 20 02`): bytes 3–4 platform ID, byte 5 zone count.
- Animation count (`03 20 03`): bytes 3–4 count, then last animation ID.

## Persistence model (power-state slots)

The controller stores animations in flash under fixed slot IDs and plays them
autonomously depending on power state — no OS software involved (this is why
the keyboard lights up in BIOS):

| Slot     | State             |
|----------|-------------------|
| `0x5B`   | AC, sleep         |
| `0x5C`   | AC, charged       |
| `0x5D`   | AC, charging      |
| `0x5E`   | DC (battery), sleep |
| `0x5F`   | DC, on            |
| `0x60`   | DC, battery low   |
| `0x61`   | post-boot default |
| `0xFFFF` | volatile "running" slot (never saved) |

To persist an effect: `remove(slot)` → `new(slot)` → select zones / add
actions → `finish+save(slot)` → `set-default(slot)`, repeated for each power
slot of interest. Flash has limited write endurance — save sparingly.

## Sources

Cross-checked against (byte sequences agree everywhere):

- OpenRGB, `Controllers/AlienwareController/` — registers this device as
  "Dell G Series LED Controller".
  <https://gitlab.com/CalcProgrammer1/OpenRGB/-/tree/master/Controllers/AlienwareController>
- `cemkaya-mpi/Dell-G-Series-Controller` (`elc.py`, `elc_constants.py`,
  `awelc.py`) <https://github.com/cemkaya-mpi/Dell-G-Series-Controller>
- T-Troll/alienfx-tools wiki ("APIv5") and its `devices.csv` zone mappings
  <https://github.com/T-Troll/alienfx-tools>
