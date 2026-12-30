#!/bin/sh
# Role: drum practice tablet. A full-screen kiosk (cage) with the drum app (github.com/mostodont01/drum-app).
#  - sound through the headphone jack (Intel SST firmware, ALSA UCM, PipeWire), HDMI audio off
#  - PySide6 + QML from Debian, songs in /home/otos/drum-library, reachable as <hostname>.local
#  - drums-app.timer installs the app from GitHub as soon as it is there, and keeps it up to date
#  - Wi-Fi watchdog without the reboot step (a song must not be cut off), screen off after 15 min without use
# Safe to run again.
set -e
F=/usr/local/lib/tablet/files
say() { echo "drums: $*"; echo "drums: $*" > /dev/tty1 2>/dev/null || true; }

say "installing packages (about 10 minutes, the tablet is usable over SSH meanwhile) ..."
export DEBIAN_FRONTEND=noninteractive
apt-get -o DPkg::Lock::Timeout=600 update -q
apt-get -o DPkg::Lock::Timeout=600 install -y -q --no-install-recommends \
    firmware-intel-sound alsa-utils alsa-ucm-conf pipewire pipewire-pulse pipewire-alsa wireplumber rtkit \
    dbus-user-session polkitd kbd cage wlr-randr libgl1-mesa-dri libegl1 libgles2 \
    python3-pyside6.qtcore python3-pyside6.qtgui python3-pyside6.qtwidgets python3-pyside6.qtqml \
    python3-pyside6.qtquick python3-pyside6.qtquickcontrols2 python3-pyside6.qtmultimedia \
    python3-pyside6.qtnetwork python3-pyside6.qtsvg python3-pyside6.qtdbus python3-mutagen python3-venv \
    qml6-module-qtquick qml6-module-qtquick-controls qml6-module-qtquick-layouts qml6-module-qtquick-templates \
    qml6-module-qtquick-window qml6-module-qtquick-effects qml6-module-qtquick-shapes \
    qml6-module-qtquick-virtualkeyboard qml6-module-qtmultimedia qml6-module-qtqml-workerscript \
    qt6-wayland qt6-virtualkeyboard-plugin qt6-svg-plugins \
    fonts-inter fonts-noto-core rsync git avahi-daemon libnss-mdns unattended-upgrades

# Sound: the HDMI output must never become the default one; first-use volume 60 % (0.6^3), then it is remembered.
echo 'blacklist snd_hdmi_lpe_audio' > /etc/modprobe.d/drums-no-hdmi-audio.conf
install -D -m 644 $F/drums-volume.conf /etc/wireplumber/wireplumber.conf.d/50-drums-volume.conf

# Closing the cover doesn't suspend (the power button still shuts down cleanly)
install -D -m 644 $F/logind-drums.conf /etc/systemd/logind.conf.d/50-drums.conf
systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target suspend-then-hibernate.target
systemctl kill -s HUP systemd-logind

# Wi-Fi watchdog (the server role's), never rebooting
install -m 755 $F/wifi-watchdog.py /usr/local/lib/tablet/wifi-watchdog.py
install -m 644 $F/wifi-watchdog.service /etc/systemd/system/
install -D -m 644 $F/wifi-watchdog-drums.conf /etc/systemd/system/wifi-watchdog.service.d/drums.conf

# Kiosk + screen + app updater
install -d -o otos -g otos /home/otos/drum-library
[ -e /etc/drums.conf ] || install -m 644 $F/drums.conf /etc/drums.conf
install -m 644 $F/61-tablet-touch.rules /etc/udev/rules.d/
install -m 755 $F/drums-kiosk.sh $F/drums-app.sh $F/drums-screen.py /usr/local/lib/tablet/
install -m 644 $F/drums-kiosk.service $F/drums-screen.service $F/drums-app.service $F/drums-app.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable drums-kiosk.service drums-app.timer drums-screen.service wifi-watchdog.service
# otos logged in before PipeWire was installed, and the HDMI sound driver is already loaded: start clean once
touch /run/tablet-reboot
say "ready, restarting. Then the drum app installs itself and starts here; nothing to press."
