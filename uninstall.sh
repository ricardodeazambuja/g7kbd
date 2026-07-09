#!/bin/sh
# Remove everything install.sh installed (keeps /etc/g7kbd.conf).
# Run as root: sudo ./uninstall.sh
set -e

if [ "$(id -u)" -ne 0 ]; then
    echo "Please run as root: sudo $0" >&2
    exit 1
fi

systemctl disable --now g7kbd.service g7kbd-resume.service 2>/dev/null || true
rm -f /etc/systemd/system/g7kbd.service /etc/systemd/system/g7kbd-resume.service
rm -f /etc/udev/rules.d/60-dellg7-keyboard-lights.rules
rm -f /usr/local/bin/g7kbd
systemctl daemon-reload
udevadm control --reload-rules

echo "Uninstalled. /etc/g7kbd.conf was kept; remove it manually if unwanted."
