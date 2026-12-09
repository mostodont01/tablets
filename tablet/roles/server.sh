#!/bin/sh
# Role: always-on server tablet.
#  - never sleeps or powers off by itself (lid, buttons, idle)
#  - Wi-Fi watchdog (wifi-watchdog): rejoins / reloads the driver / reboots when the Wi-Fi drops; power saving off
#  - automatic security updates (unattended-upgrades; no automatic reboots)
#  - battery-care: battery kept between 70 and 80 % (charge voltage 4.10 V + input limit), hourly health log
#  - screen off (tablet-screen): type the PIN (default 123) to turn it on, off again after 5 min without keys
#  - status page on the screen (tablet-status, tty2): network, battery, services, backups; Enter = shell on tty1
set -e
F=/usr/local/lib/tablet/files

# 1. Never sleep / power off
install -D -m 644 $F/logind-server.conf /etc/systemd/logind.conf.d/50-server.conf
systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target suspend-then-hibernate.target
systemctl kill -s HUP systemd-logind          # reload logind's settings

# 2. Wi-Fi watchdog (also keeps power saving off; replaces wifi-powersave-off.service, which ran before wlan0 existed)
if [ -e /etc/systemd/system/wifi-powersave-off.service ]; then
    systemctl disable wifi-powersave-off.service || true
    rm -f /etc/systemd/system/wifi-powersave-off.service
fi
install -m 755 $F/wifi-watchdog.py /usr/local/lib/tablet/wifi-watchdog.py
install -m 644 $F/wifi-watchdog.service /etc/systemd/system/

# 3. Automatic security updates (Debian's default: security only); a new kernel waits for the next reboot
DEBIAN_FRONTEND=noninteractive apt-get install -y unattended-upgrades
echo unattended-upgrades unattended-upgrades/enable_auto_updates boolean true | debconf-set-selections
dpkg-reconfigure -f noninteractive unattended-upgrades
install -m 644 $F/52unattended-upgrades-tablet /etc/apt/apt.conf.d/   # + Tailscale

# 4. Battery care (AXP288 only: skipped where the charger isn't there)
if [ -e /sys/class/power_supply/axp288_charger ]; then
    install -m 755 $F/battery-care.py /usr/local/lib/tablet/battery-care.py
    [ -e /etc/battery-care.conf ] || install -m 644 $F/battery-care.conf /etc/battery-care.conf
    install -m 644 $F/battery-care.service /etc/systemd/system/
    systemctl daemon-reload
    systemctl enable battery-care.service
    systemctl restart battery-care.service
fi

# 5. Screen off + PIN
install -m 755 $F/tablet-screen.py /usr/local/lib/tablet/tablet-screen.py
install -m 755 $F/tabscreen /usr/local/bin/tabscreen
[ -e /etc/tablet-screen.conf ] || install -m 644 $F/tablet-screen.conf /etc/tablet-screen.conf
install -m 644 $F/tablet-screen.service /etc/systemd/system/

# 6. Status page on tty2 (what the screen shows when it is on)
install -m 755 $F/tablet-status.py /usr/local/lib/tablet/tablet-status.py
ln -sf /usr/local/lib/tablet/tablet-status.py /usr/local/bin/tablet-status
install -m 644 $F/tablet-status.service /etc/systemd/system/

systemctl daemon-reload
systemctl enable --now wifi-watchdog.service tablet-screen.service tablet-status.service
systemctl restart wifi-watchdog.service tablet-status.service    # pick up new versions when the role runs again
