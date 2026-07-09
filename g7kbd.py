#!/usr/bin/env python3
"""Control the 4-zone RGB keyboard backlight of Dell G-series laptops (G5/G7).

Talks directly to the Alienware AW-ELC USB LED controller (187c:0550) through
/dev/hidrawN using HID feature reports — no external dependencies.

Protocol: "AlienFX API v5" / AW-ELC, as implemented by Alienware Command
Center on Windows and documented by the OpenRGB project
(Controllers/AlienwareController) and T-Troll/alienfx-tools.

Usage examples:
    g7kbd.py status                   # firmware, platform id, zone count
    g7kbd.py solid ff6600             # all zones solid orange
    g7kbd.py solid ff0000 -z 0        # zone 0 (left) red
    g7kbd.py morph ff0000 0000ff      # morph between red and blue
    g7kbd.py pulse 00ff00             # pulse green
    g7kbd.py rainbow                  # rainbow wave across zones
    g7kbd.py dim 50                   # dim all zones to 50%
    g7kbd.py off                      # everything off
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

# hidraw ioctls: _IOC(_IOC_READ|_IOC_WRITE, 'H', nr, size)
def _hidioc(nr, size):
    return (3 << 30) | (size << 16) | (ord('H') << 8) | nr

HIDIOCSFEATURE = _hidioc(0x06, BUF_SIZE)
HIDIOCGFEATURE = _hidioc(0x07, BUF_SIZE)


def find_device():
    """Locate the AW-ELC hidraw node via sysfs."""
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
        return {
            'firmware': '%d.%d.%d' % (fw[3], fw[4], fw[5]),
            'platform_id': cfg[3] << 8 | cfg[4],
            'zones': cfg[5],
        }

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

    def apply(self, zone_actions, save=False):
        """zone_actions: {zone_index: [(mode, duration, tempo, rgb), ...]}

        Volatile (default): play immediately from the non-saved slot; lost on
        reboot/suspend. With save=True: write to the controller's persistent
        power-state slots (survives reboot, no OS software needed), with the
        lights off during sleep.
        """
        if not save:
            self._write_slot(ANIM_SLOT_VOLATILE, zone_actions, save=False)
            return

        zones = list(zone_actions.keys())
        off = {z: [(MODE_COLOR, DEFAULT_DURATION, DEFAULT_TEMPO, 0x000000)] for z in zones}
        for slot in (SLOT_AC_CHARGED, SLOT_AC_CHARGING, SLOT_DC_ON):
            self._write_slot(slot, zone_actions, save=True)
        for slot in (SLOT_AC_SLEEP, SLOT_DC_SLEEP):
            self._write_slot(slot, off, save=True)


def parse_color(s):
    s = s.lstrip('#')
    names = {'red': 'ff0000', 'green': '00ff00', 'blue': '0000ff',
             'white': 'ffffff', 'orange': 'ff6600', 'yellow': 'ffff00',
             'purple': '800080', 'cyan': '00ffff', 'pink': 'ff69b4',
             'off': '000000', 'black': '000000'}
    s = names.get(s.lower(), s)
    if len(s) != 6:
        raise argparse.ArgumentTypeError('color must be RRGGBB hex or a known name')
    return int(s, 16)


def parse_zones(s):
    return [int(z) for z in s.split(',')]


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('-d', '--device', help='hidraw device path (default: autodetect)')
    p.add_argument('-z', '--zones', type=parse_zones,
                   help='comma-separated zone indices (default: all)')
    p.add_argument('-v', '--verbose', action='store_true', help='print raw packets')
    p.add_argument('--dry-run', action='store_true', help='print packets, do not send')
    p.add_argument('--save', action='store_true',
                   help='EXPERIMENTAL: save to controller flash as power-on default')
    p.add_argument('--period', type=int, default=DEFAULT_DURATION,
                   help='animation period in ms (pulse/morph/rainbow)')
    p.add_argument('--tempo', type=int, default=DEFAULT_TEMPO,
                   help='animation tempo 0x64-0xFA (pulse/morph/rainbow)')

    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('status', help='show firmware version, platform id, zone count')
    sp = sub.add_parser('solid', help='set solid color')
    sp.add_argument('color', type=parse_color)
    sp = sub.add_parser('pulse', help='pulse a color')
    sp.add_argument('color', type=parse_color)
    sp = sub.add_parser('morph', help='morph between two colors')
    sp.add_argument('color1', type=parse_color)
    sp.add_argument('color2', type=parse_color)
    sp = sub.add_parser('breathe', help='fade a color in and out')
    sp.add_argument('color', type=parse_color)
    sub.add_parser('rainbow', help='rainbow wave (phase-shifted per zone)')
    sub.add_parser('spectrum', help='all zones cycle through the rainbow together')
    sp = sub.add_parser('dim', help='set dim percentage (0 = full brightness, 100 = off)')
    sp.add_argument('percent', type=int)
    sub.add_parser('off', help='turn all zones off')
    sub.add_parser('reset', help='reset the controller')
    args = p.parse_args()

    device = args.device or find_device()
    if not device and not args.dry_run:
        sys.exit('AW-ELC controller (187c:0550) not found. Is this a Dell G-series '
                 'with the 4-zone RGB keyboard?')
    try:
        dev = AWELC(device or '/dev/null', verbose=args.verbose, dry_run=args.dry_run)
    except PermissionError:
        sys.exit('Permission denied opening %s.\n'
                 'Install the udev rule (see README.md) or run with sudo.' % device)

    try:
        if args.cmd == 'status':
            info = dev.get_info()
            print('device      : %s' % device)
            print('firmware    : %s' % info['firmware'])
            print('platform id : 0x%04X' % info['platform_id'])
            print('zones       : %d' % info['zones'])
            return

        if args.cmd == 'reset':
            dev.reset()
            return

        zones = args.zones
        if zones is None:
            zones = list(range(dev.get_info()['zones'])) if not args.dry_run else [0, 1, 2, 3]

        if args.cmd == 'dim':
            dev.dim(max(0, min(100, args.percent)), zones)
            return

        per, tempo = args.period, args.tempo
        if args.cmd == 'solid':
            actions = [(MODE_COLOR, DEFAULT_DURATION, DEFAULT_TEMPO, args.color)]
            zone_actions = {z: actions for z in zones}
        elif args.cmd == 'off':
            actions = [(MODE_COLOR, DEFAULT_DURATION, DEFAULT_TEMPO, 0x000000)]
            zone_actions = {z: actions for z in zones}
        elif args.cmd == 'pulse':
            actions = [(MODE_PULSE, per, tempo, args.color)]
            zone_actions = {z: actions for z in zones}
        elif args.cmd == 'morph':
            actions = [(MODE_MORPH, per, tempo, args.color1),
                       (MODE_MORPH, per, tempo, args.color2)]
            zone_actions = {z: actions for z in zones}
        elif args.cmd == 'breathe':
            actions = [(MODE_MORPH, per, tempo, args.color),
                       (MODE_MORPH, per, tempo, 0x000000)]
            zone_actions = {z: actions for z in zones}
        elif args.cmd == 'spectrum':
            actions = [(MODE_MORPH, per, tempo, c) for c in RAINBOW]
            zone_actions = {z: actions for z in zones}
        elif args.cmd == 'rainbow':
            zone_actions = {}
            for i, z in enumerate(zones):
                shifted = RAINBOW[-i:] + RAINBOW[:-i] if i else RAINBOW
                zone_actions[z] = [(MODE_MORPH, per, tempo, c) for c in shifted]

        dev.apply(zone_actions, save=args.save)
    finally:
        dev.close()


if __name__ == '__main__':
    main()
