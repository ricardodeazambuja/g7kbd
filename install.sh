#!/bin/sh
# Install g7kbd system-wide: CLI, udev rule, config, and systemd services.
# Run as root: sudo ./install.sh
set -e

if [ "$(id -u)" -ne 0 ]; then
    echo "Please run as root: sudo $0" >&2
    exit 1
fi

cd "$(dirname "$0")"

BIN=/usr/local/bin/g7kbd

install -m 755 g7kbd.py "$BIN"
install -m 755 g7kbd-hotkeyd.py "$BIN-hotkeyd"
install -m 644 60-dellg7-keyboard-lights.rules /etc/udev/rules.d/
install -m 644 61-g7kbd-hotkey.hwdb /etc/udev/hwdb.d/
install -m 644 systemd/g7kbd.service systemd/g7kbd-resume.service \
               systemd/g7kbd-hotkey.service /etc/systemd/system/

# Keep an existing config; install the default only on first install
if [ ! -f /etc/g7kbd.conf ]; then
    install -m 644 g7kbd.conf /etc/g7kbd.conf
fi

udevadm control --reload-rules
systemd-hwdb update
udevadm trigger
systemctl daemon-reload
systemctl enable g7kbd.service g7kbd-resume.service g7kbd-hotkey.service
systemctl start g7kbd.service g7kbd-hotkey.service

echo
echo "Installed. The lights were just set from /etc/g7kbd.conf — edit that file"
echo "and run 'sudo systemctl restart g7kbd' to change the boot/resume look."
echo "For ad-hoc control just run: g7kbd solid ff6600   (no root needed)"
