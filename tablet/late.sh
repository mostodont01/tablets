#!/bin/sh
# preseed/late_command: turn the fresh Debian into a tablet like the first tablet (server). Runs in the installer, system at /target.
set -e
T=/target
S=/cdrom/tablet
. $S/lib.sh

set -- $(pick_host $S/hosts.map)
name=$1; shift
roles="$*"
logger -t tablet "hostname $name, roles: ${roles:-none}"
echo "$name" > $T/etc/hostname
sed -i "/^127\.0\.1\.1/d" $T/etc/hosts
sed -i "/^127\.0\.0\.1/a 127.0.1.1\t$name" $T/etc/hosts      # with a static address the installer writes no such line
# The settings that work now: base-installer copied them early, so a Wi-Fi set up again later was lost.
cp /etc/network/interfaces $T/etc/network/interfaces
echo "$roles" > $T/etc/tablet-roles

# SSH: key only, no root login.
install -d -m 700 -o 1000 -g 1000 $T/home/otos/.ssh
install -m 600 -o 1000 -g 1000 $S/authorized_keys $T/home/otos/.ssh/authorized_keys
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin no\n' > $T/etc/ssh/sshd_config.d/10-keyonly.conf

# sudo without a password; the user's password is locked (console auto-login + SSH key are the ways in).
echo 'otos ALL=(ALL) NOPASSWD:ALL' > $T/etc/sudoers.d/otos
chmod 440 $T/etc/sudoers.d/otos
chroot $T usermod -p "!" otos

# Console auto-login on tty1.
mkdir -p $T/etc/systemd/system/getty@tty1.service.d
printf '[Service]\nExecStart=\nExecStart=-/sbin/agetty --autologin otos --noclear %%I $TERM\n' \
    > $T/etc/systemd/system/getty@tty1.service.d/autologin.conf

# First boot: run the roles (they need the network, which the installer's chroot doesn't have reliably).
install -d $T/usr/local/lib/tablet/roles
install -m 755 $S/roles/*.sh $T/usr/local/lib/tablet/roles/
cp -R $S/files $T/usr/local/lib/tablet/files          # config files and services the roles install
[ -e $T/usr/local/lib/tablet/files/ts-authkey ] && chmod 600 $T/usr/local/lib/tablet/files/ts-authkey
install -m 755 $S/firstboot.sh $T/usr/local/sbin/tablet-firstboot
install -m 644 $S/tablet-firstboot.service $T/etc/systemd/system/
# Rejoin the Wi-Fi by itself from the very first boot: the roles wait for the network, and ifupdown tries only once.
install -m 755 $S/files/wifi-watchdog.py $T/usr/local/lib/tablet/wifi-watchdog.py
install -m 644 $S/files/wifi-watchdog.service $T/etc/systemd/system/
in-target systemctl enable wifi-watchdog.service
in-target systemctl enable tablet-firstboot.service
