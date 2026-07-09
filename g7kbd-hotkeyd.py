#!/usr/bin/env python3
# g7kbd-hotkeyd — Fn+F10 brightness-cycle daemon for Dell G-series RGB keyboards
# Copyright (C) 2026  Ricardo de Azambuja
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""Listen for the keyboard-backlight hotkey (Fn+F10) and cycle brightness.

Fn+F10 on these laptops emits AT scancode 0x69, which the companion hwdb file
maps to KEY_KBDILLUMTOGGLE. This daemon watches the internal keyboard's evdev
node for that key and cycles the AW-ELC dim level circular-buffer style:
100% -> 50% -> off -> 100% ... exactly like Alienware Command Center does.

Runs as root (systemd unit g7kbd-hotkey.service); stdlib only.
"""

import glob
import os
import select
import struct
import subprocess
import sys
import time

KEYBOARD_NAME = 'AT Translated Set 2 keyboard'
KEY_KBDILLUMTOGGLE = 228
EV_KEY = 0x01
KEY_PRESSED = 1

# dim percentages to cycle through (0 = full brightness, 100 = off)
DIM_LEVELS = (0, 50, 100)

# struct input_event on 64-bit: time (2 longs), type, code, value
EVENT_FORMAT = 'llHHi'
EVENT_SIZE = struct.calcsize(EVENT_FORMAT)

G7KBD = os.environ.get('G7KBD', '/usr/local/bin/g7kbd')


def find_keyboard_event():
    """Return the /dev/input/eventN node of the internal keyboard."""
    name, handlers = None, None
    with open('/proc/bus/input/devices') as f:
        for line in f:
            if line.startswith('N: Name='):
                name = line.split('=', 1)[1].strip().strip('"')
            elif line.startswith('H: Handlers=') and name == KEYBOARD_NAME:
                handlers = line.split('=', 1)[1].split()
                for h in handlers:
                    if h.startswith('event'):
                        return '/dev/input/' + h
    return None


def set_dim(percent):
    try:
        subprocess.run([G7KBD, 'dim', str(percent)], check=True, timeout=30)
    except (subprocess.SubprocessError, OSError) as e:
        print('g7kbd dim failed: %s' % e, file=sys.stderr, flush=True)


def main():
    level = 0                            # assume full brightness at start
    while True:
        node = find_keyboard_event()
        if not node:
            print('internal keyboard not found, retrying in 10 s',
                  file=sys.stderr, flush=True)
            time.sleep(10)
            continue

        try:
            fd = os.open(node, os.O_RDONLY)
        except OSError as e:
            print('cannot open %s: %s — retrying in 10 s' % (node, e),
                  file=sys.stderr, flush=True)
            time.sleep(10)
            continue

        print('listening on %s for KEY_KBDILLUMTOGGLE' % node, flush=True)
        try:
            while True:
                r, _, _ = select.select([fd], [], [])
                data = os.read(fd, EVENT_SIZE)
                if len(data) < EVENT_SIZE:
                    break
                _, _, etype, code, value = struct.unpack(EVENT_FORMAT, data)
                if etype == EV_KEY and code == KEY_KBDILLUMTOGGLE and value == KEY_PRESSED:
                    level = (level + 1) % len(DIM_LEVELS)
                    print('hotkey: dim -> %d%%' % DIM_LEVELS[level], flush=True)
                    set_dim(DIM_LEVELS[level])
        except OSError:
            pass                         # device went away (e.g. suspend); reopen
        finally:
            os.close(fd)
        time.sleep(2)


if __name__ == '__main__':
    main()
