#!/usr/bin/env python3
# g7kbd — Dell G-series RGB keyboard backlight control for Linux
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
"""Control the 4-zone RGB keyboard backlight of Dell G-series laptops (G5/G7).

Talks directly to the Alienware AW-ELC USB LED controller (187c:0550/0551)
through /dev/hidrawN using HID feature reports — no external dependencies.
The device is discovered automatically.

Easy: give it colors (names or RRGGBB hex).

    g7kbd red                        # whole keyboard red
    g7kbd ff6600                     # whole keyboard orange
    g7kbd red green blue white       # one color per zone (left,middle,right,numpad)
    g7kbd rainbow                    # rainbow wave
    g7kbd off                        # everything off
    g7kbd dim 50                     # 0 = full brightness, 100 = off

Advanced: per-zone effect specs `zone=effect:args`, chainable with `+`.
Zones: 0/left, 1/middle, 2/right, 3/numpad, kb (=left+middle+right), all.

    g7kbd numpad=pulse:red kb=white
    g7kbd left=morph:red:blue:1500 right=breathe:purple
    g7kbd all=color:red+morph:red:blue      # action chain: red, then morph
    g7kbd --save white                      # persist to controller flash
    g7kbd --slot 0x60 red                   # program the battery-low flash slot
    g7kbd raw 03 20 02                      # send a raw packet, print the reply

Effects: color (alias solid), pulse, morph, breathe, spectrum, rainbow, off.
Optional numeric args after the colors: period_ms, then tempo.
E.g. morph:red:blue:1500:200 = period 1500 ms, tempo 200.

This file is also a Python module:

    from g7kbd import AWELC, find_device
    dev = AWELC(find_device())
    dev.apply({0: [(0x00, 2000, 0xFA, 0xFF0000)]})   # zone 0 solid red

Documentation: docs/advanced.md (CLI grammar, Python API) and docs/protocol.md.
"""

import argparse
import fcntl
import glob
import os
import sys
import time

VENDOR_ID = 0x187C
PRODUCT_IDS = (0x0550, 0x0551)          # AW-ELC variants (Dell G series)

REPORT_SIZE = 33                        # HID feature report payload
BUF_SIZE = REPORT_SIZE + 1              # + leading report-ID byte (0)

# Commands (byte 1 of the payload; byte 0 is always 0x03)
CMD_REPORT = 0x20                       # query controller
CMD_USER_ANIM = 0x21                    # animation begin/finish/select
CMD_SELECT_ZONES = 0x23                 # choose zones for following actions
CMD_ADD_ACTION = 0x24                   # add color/pulse/morph action
CMD_DIM = 0x26                          # per-zone dim percentage
CMD_SET_COLOR = 0x27                    # direct color set (volatile)
CMD_RESET = 0x28

# CMD_REPORT subcommands
REPORT_FIRMWARE = 0x00
REPORT_STATUS = 0x01
REPORT_CONFIG = 0x02
REPORT_ANIM_COUNT = 0x03

# CMD_USER_ANIM subcommands
ANIM_NEW = 0x0001
ANIM_FINISH_SAVE = 0x0002
ANIM_FINISH_PLAY = 0x0003
ANIM_REMOVE = 0x0004
ANIM_PLAY = 0x0005
ANIM_SET_DEFAULT = 0x0006
ANIM_SET_STARTUP = 0x0007

ANIM_SLOT_VOLATILE = 0xFFFF             # non-saved animation slot

# Persistent power-state animation slots (stored in controller flash)
SLOT_AC_SLEEP = 0x5B
SLOT_AC_CHARGED = 0x5C
SLOT_AC_CHARGING = 0x5D
SLOT_DC_SLEEP = 0x5E
SLOT_DC_ON = 0x5F
SLOT_DC_LOW = 0x60
SLOT_POST_BOOT = 0x61

# Action modes
MODE_COLOR = 0x00
MODE_PULSE = 0x01
MODE_MORPH = 0x02

DEFAULT_DURATION = 2000                 # ms, as used by AWCC for static color
DEFAULT_TEMPO = 0x00FA                  # max tempo, as used by AWCC

RAINBOW = (0xFF0000, 0xFFA500, 0xFFFF00, 0x008000, 0x00BFFF, 0x0000FF, 0x800080)

COLOR_NAMES = {
    'red': 0xFF0000, 'green': 0x00FF00, 'blue': 0x0000FF,
    'white': 0xFFFFFF, 'orange': 0xFF6600, 'yellow': 0xFFFF00,
    'purple': 0x800080, 'magenta': 0xFF00FF, 'cyan': 0x00FFFF,
    'pink': 0xFF69B4, 'teal': 0x008080, 'lime': 0xBFFF00,
    'black': 0x000000, 'off': 0x000000,
}

ZONE_NAMES = {
    'left': [0], 'l': [0], '0': [0],
    'middle': [1], 'mid': [1], 'm': [1], '1': [1],
    'right': [2], 'r': [2], '2': [2],
    'numpad': [3], 'num': [3], 'n': [3], '3': [3],
    'kb': [0, 1, 2],
    'all': None,                        # resolved to every zone at runtime
}

# hidraw ioctls: _IOC(_IOC_READ|_IOC_WRITE, 'H', nr, size)
def _hidioc(nr, size):
    return (3 << 30) | (size << 16) | (ord('H') << 8) | nr

HIDIOCSFEATURE = _hidioc(0x06, BUF_SIZE)
HIDIOCGFEATURE = _hidioc(0x07, BUF_SIZE)


def find_device():
    """Locate the AW-ELC hidraw node via sysfs (auto-discovery)."""
    ids = ['%04X:0000%04X:0000%04X' % (3, VENDOR_ID, pid) for pid in PRODUCT_IDS]
    for syspath in sorted(glob.glob('/sys/class/hidraw/hidraw*')):
        try:
            with open(os.path.join(syspath, 'device', 'uevent')) as f:
                uevent = f.read()
        except OSError:
            continue
        for hid_id in ids:
            if hid_id in uevent:
                return '/dev/' + os.path.basename(syspath)
    return None


class AWELC:
    """Driver for the Alienware AW-ELC LED controller ("AlienFX API v5")."""

    def __init__(self, path, verbose=False, dry_run=False):
        self.path = path
        self.verbose = verbose
        self.dry_run = dry_run
        self.fd = None
        if not dry_run:
            self.fd = os.open(path, os.O_RDWR)

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _send(self, payload, delay=0.06):
        """Send one 33-byte feature report (payload starts with 0x03)."""
        buf = bytearray(BUF_SIZE)
        buf[0] = 0x00                   # report ID (device uses unnumbered reports)
        buf[1:1 + len(payload)] = payload
        if self.verbose or self.dry_run:
            print('>', bytes(buf[1:]).hex(' '))
        if self.dry_run:
            return
        fcntl.ioctl(self.fd, HIDIOCSFEATURE, bytes(buf))
        time.sleep(delay)

    def _response(self):
        """Read the controller's reply via GET_FEATURE."""
        if self.dry_run:
            return bytes(REPORT_SIZE)
        buf = bytearray(BUF_SIZE)
        fcntl.ioctl(self.fd, HIDIOCGFEATURE, buf)
        # Depending on kernel/report numbering the payload may or may not be
        # preceded by the report-ID byte; normalize to start at 0x03.
        data = bytes(buf)
        if data[0] != 0x03 and data[1] == 0x03:
            data = data[1:]
        if self.verbose:
            print('<', data[:REPORT_SIZE].hex(' '))
        return data[:REPORT_SIZE]

    # ----- protocol commands -------------------------------------------------

    def send_raw(self, payload):
        """Send an arbitrary packet and return the controller's reply."""
        self._send(bytes(payload))
        return self._response()

    def query(self, subcommand):
        self._send(bytes([0x03, CMD_REPORT, subcommand]))
        return self._response()

    def user_anim(self, sub, anim, duration=0):
        delay = 1.0 if sub in (ANIM_FINISH_PLAY, ANIM_FINISH_SAVE) else 0.06
        self._send(bytes([0x03, CMD_USER_ANIM,
                          sub >> 8, sub & 0xFF,
                          anim >> 8, anim & 0xFF,
                          duration >> 8, duration & 0xFF]), delay)
        return self._response()

    def select_zones(self, zones):
        n = len(zones)
        self._send(bytes([0x03, CMD_SELECT_ZONES, 0x01, n >> 8, n & 0xFF]) + bytes(zones))
        return self._response()

    def add_actions(self, actions):
        """actions: list of (mode, duration_ms, tempo, rgb) — max 3 per packet."""
        for i in range(0, len(actions), 3):
            chunk = actions[i:i + 3]
            payload = bytearray([0x03, CMD_ADD_ACTION])
            for mode, duration, tempo, rgb in chunk:
                payload += bytes([mode,
                                  duration >> 8, duration & 0xFF,
                                  tempo >> 8, tempo & 0xFF,
                                  (rgb >> 16) & 0xFF, (rgb >> 8) & 0xFF, rgb & 0xFF])
            self._send(bytes(payload))
            self._response()

    def dim(self, percent, zones):
        n = len(zones)
        self._send(bytes([0x03, CMD_DIM, percent, n >> 8, n & 0xFF]) + bytes(zones))
        return self._response()

    def reset(self):
        self._send(bytes([0x03, CMD_RESET]))
        return self._response()

    # ----- high-level operations ---------------------------------------------

    def get_info(self):
        fw = self.query(REPORT_FIRMWARE)
        cfg = self.query(REPORT_CONFIG)
        anim = self.query(REPORT_ANIM_COUNT)
        return {
            'firmware': '%d.%d.%d' % (fw[3], fw[4], fw[5]),
            'platform_id': cfg[3] << 8 | cfg[4],
            'zones': cfg[5],
            'animations': anim[3] << 8 | anim[4],
        }

    def zone_count(self):
        if self.dry_run:
            return 4
        return self.get_info()['zones']

    def _write_slot(self, slot, zone_actions, save):
        if save:
            self.user_anim(ANIM_REMOVE, slot)
        self.user_anim(ANIM_NEW, slot)
        for zone, actions in zone_actions.items():
            self.select_zones([zone])
            self.add_actions(actions)
        if save:
            self.user_anim(ANIM_FINISH_SAVE, slot)
            self.user_anim(ANIM_SET_DEFAULT, slot)
        else:
            self.user_anim(ANIM_FINISH_PLAY, slot)

    def apply(self, zone_actions, save=False, slot=None):
        """zone_actions: {zone_index: [(mode, duration, tempo, rgb), ...]}

        Default: play immediately from the volatile slot (lost on
        reboot/suspend). save=True: write to the controller's persistent
        power-state slots (survives reboot with no OS software; lights off
        during sleep). slot=N: write only that flash slot (advanced).
        """
        if slot is not None:
            self._write_slot(slot, zone_actions, save=True)
            return
        if not save:
            self._write_slot(ANIM_SLOT_VOLATILE, zone_actions, save=False)
            return

        zones = list(zone_actions.keys())
        off = {z: [(MODE_COLOR, DEFAULT_DURATION, DEFAULT_TEMPO, 0x000000)] for z in zones}
        for s in (SLOT_AC_CHARGED, SLOT_AC_CHARGING, SLOT_DC_ON):
            self._write_slot(s, zone_actions, save=True)
        for s in (SLOT_AC_SLEEP, SLOT_DC_SLEEP):
            self._write_slot(s, off, save=True)


# ----- CLI -------------------------------------------------------------------

def parse_color(s):
    t = s.lstrip('#').lower()
    if t in COLOR_NAMES:
        return COLOR_NAMES[t]
    if len(t) == 6:
        try:
            return int(t, 16)
        except ValueError:
            pass
    raise ValueError('%r is not a color (use a name like "red" or RRGGBB hex)' % s)


def is_color(s):
    try:
        parse_color(s)
        return True
    except ValueError:
        return False


def build_effect(name, colors, period, tempo, zone_index=0):
    """Return the action list for one effect."""
    if name in ('color', 'solid', 'c'):
        return [(MODE_COLOR, DEFAULT_DURATION, DEFAULT_TEMPO, colors[0])]
    if name in ('pulse', 'p'):
        return [(MODE_PULSE, period, tempo, colors[0])]
    if name == 'morph':
        return [(MODE_MORPH, period, tempo, colors[0]),
                (MODE_MORPH, period, tempo, colors[1])]
    if name == 'breathe':
        return [(MODE_MORPH, period, tempo, colors[0]),
                (MODE_MORPH, period, tempo, 0x000000)]
    if name == 'spectrum':
        return [(MODE_MORPH, period, tempo, c) for c in RAINBOW]
    if name == 'rainbow':
        shifted = RAINBOW[-zone_index:] + RAINBOW[:-zone_index] if zone_index else RAINBOW
        return [(MODE_MORPH, period, tempo, c) for c in shifted]
    if name == 'off':
        return [(MODE_COLOR, DEFAULT_DURATION, DEFAULT_TEMPO, 0x000000)]
    raise ValueError('unknown effect %r' % name)


EFFECT_COLOR_COUNT = {'color': 1, 'solid': 1, 'c': 1, 'pulse': 1, 'p': 1,
                      'morph': 2, 'breathe': 1, 'spectrum': 0, 'rainbow': 0,
                      'off': 0}


def parse_effect_chain(spec, period, tempo):
    """Parse 'effect:args+effect:args' into a list of effect descriptors.

    Returns [(name, colors, period, tempo), ...]. A bare color means solid.
    """
    chain = []
    for part in spec.split('+'):
        fields = part.split(':')
        name = fields[0].lower()
        if name not in EFFECT_COLOR_COUNT:
            # bare color → solid
            chain.append(('color', [parse_color(fields[0])], period, tempo))
            continue
        want = EFFECT_COLOR_COUNT[name]
        args = fields[1:]
        if len(args) < want:
            raise ValueError('%s needs %d color(s), e.g. %s' %
                             (name, want, name + ':red' * max(want, 1)))
        colors = [parse_color(a) for a in args[:want]]
        nums = [int(a) for a in args[want:]]
        p = nums[0] if len(nums) > 0 else period
        t = nums[1] if len(nums) > 1 else tempo
        chain.append((name, colors, p, t))
    return chain


def resolve_zones(name, all_zones):
    key = name.lower()
    if key not in ZONE_NAMES:
        raise ValueError('unknown zone %r (use 0-3, left, middle, right, numpad, kb, all)' % name)
    zones = ZONE_NAMES[key]
    return list(all_zones) if zones is None else zones


def specs_to_zone_actions(specs, all_zones, period, tempo):
    """Turn CLI spec tokens into {zone: [actions]}."""
    bare = all('=' not in s for s in specs)
    zone_chains = {}

    if bare and len(specs) > 1 and all(is_color(s) for s in specs):
        # positional colors: one per zone
        if len(specs) > len(all_zones):
            raise ValueError('%d colors given but only %d zones' % (len(specs), len(all_zones)))
        for i, s in enumerate(specs):
            zone_chains[all_zones[i]] = [('color', [parse_color(s)], period, tempo)]
    else:
        for s in specs:
            if '=' in s:
                zpart, spec = s.split('=', 1)
                zones = resolve_zones(zpart, all_zones)
            else:
                zones, spec = list(all_zones), s
            chain = parse_effect_chain(spec, period, tempo)
            for z in zones:
                zone_chains[z] = chain

    zone_actions = {}
    for z, chain in zone_chains.items():
        actions = []
        for name, colors, p, t in chain:
            actions.extend(build_effect(name, colors, p, t, zone_index=z))
        zone_actions[z] = actions
    return zone_actions


SUBCOMMANDS = ('set', 'status', 'dim', 'reset', 'raw')

# options that consume a following value (needed to find the first positional)
VALUE_OPTS = ('-d', '--device', '-z', '--zones', '--period', '--tempo', '--slot')


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)

    # Default subcommand: anything that isn't a known subcommand is a
    # color/effect spec for `set`, so `g7kbd red` just works.
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ('-h', '--help') or not a.startswith('-'):
            break
        i += 1 + (a in VALUE_OPTS)
    if i < len(argv) and argv[i] not in SUBCOMMANDS and argv[i] not in ('-h', '--help'):
        argv.insert(i, 'set')

    p = argparse.ArgumentParser(
        prog='g7kbd',
        description=__doc__.split('\n\n')[0],
        epilog='Run "g7kbd set --help" for the color/effect syntax. '
               'Zones: 0/left, 1/middle, 2/right, 3/numpad.',
    )
    p.add_argument('-d', '--device', help='hidraw device path (default: autodetect)')
    p.add_argument('-v', '--verbose', action='store_true', help='print raw packets')
    p.add_argument('--dry-run', action='store_true', help='print packets, do not send')

    sub = p.add_subparsers(dest='cmd', required=True)

    sp = sub.add_parser('set', help='set colors/effects (default subcommand)',
                        description='Specs: a color ("red", "ff6600"), one color per zone '
                                    '("red green blue white"), or zone=effect specs '
                                    '("numpad=pulse:red kb=white", "all=morph:red:blue:1500"). '
                                    'Chain actions with "+": "all=color:red+morph:red:blue". '
                                    'Effects: color, pulse, morph, breathe, spectrum, rainbow, off.')
    sp.add_argument('specs', nargs='+', metavar='SPEC')
    sp.add_argument('--period', type=int, default=DEFAULT_DURATION,
                    help='default effect period in ms (default %(default)s)')
    sp.add_argument('--tempo', type=int, default=DEFAULT_TEMPO,
                    help='default effect tempo (default 0x%X)' % DEFAULT_TEMPO)
    sp.add_argument('--save', action='store_true',
                    help='persist to controller flash as the power-on default')
    sp.add_argument('--slot', type=lambda s: int(s, 0), default=None,
                    help='advanced: write only this flash slot (e.g. 0x60 = battery low, '
                         '0x5F = on battery, 0x5C/0x5D = on AC)')

    sub.add_parser('status', help='show firmware, platform id, zone and animation count')

    sp = sub.add_parser('dim', help='set dim percentage (0 = full brightness, 100 = off)')
    sp.add_argument('percent', type=int)
    sp.add_argument('-z', '--zones', default='all',
                    help='zone list, e.g. "0,3" or "numpad" (default: all)')

    sub.add_parser('reset', help='reset the controller')

    sp = sub.add_parser('raw', help='advanced: send a raw packet, print the reply')
    sp.add_argument('bytes', nargs='+', metavar='HEX',
                    help='payload bytes, e.g.: 03 20 02 (zero-padded to 33)')

    args = p.parse_args(argv)

    device = args.device or find_device()
    dry_run = getattr(args, 'dry_run', False) or (args.cmd == 'set' and args.dry_run)
    if not device and not dry_run:
        sys.exit('AW-ELC controller (187c:0550/0551) not found — this tool needs a '
                 'Dell G-series/Alienware laptop with the 4-zone RGB keyboard.\n'
                 'Check with: lsusb | grep 187c')
    try:
        dev = AWELC(device or '/dev/null', verbose=args.verbose, dry_run=dry_run)
    except PermissionError:
        sys.exit('Permission denied opening %s.\n'
                 'Install the udev rule (sudo ./install.sh, see README.md) '
                 'or run with sudo.' % device)

    with dev:
        if args.cmd == 'status':
            info = dev.get_info()
            print('device      : %s' % device)
            print('firmware    : %s' % info['firmware'])
            print('platform id : 0x%04X' % info['platform_id'])
            print('zones       : %d' % info['zones'])
            print('animations  : %d stored' % info['animations'])
        elif args.cmd == 'reset':
            dev.reset()
        elif args.cmd == 'raw':
            payload = bytes(int(b, 16) for b in ' '.join(args.bytes).split())
            reply = dev.send_raw(payload)
            print(reply.hex(' '))
        elif args.cmd == 'dim':
            all_zones = list(range(dev.zone_count()))
            zones = []
            for part in args.zones.split(','):
                zones.extend(resolve_zones(part, all_zones))
            dev.dim(max(0, min(100, args.percent)), sorted(set(zones)))
        elif args.cmd == 'set':
            all_zones = list(range(dev.zone_count()))
            try:
                zone_actions = specs_to_zone_actions(args.specs, all_zones,
                                                     args.period, args.tempo)
            except ValueError as e:
                p.error(str(e))
            dev.apply(zone_actions, save=args.save, slot=args.slot)


if __name__ == '__main__':
    main()
