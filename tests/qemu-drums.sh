#!/usr/bin/env bash
# End-to-end test of the default tablet (drums role): unattended install in QEMU with a MAC that is NOT in hosts.map,
# then: the real app from GitHub starts, a local stand-in (tests/standin) replaces it as an update: kiosk, rotation, touch, sound
# path, crash restart, reboot. The test ISO's hosts.map needs a "*  drums  drums" line.
# VENTOY=<release folder> OVMF32=<folder with the 32-bit firmware>: install from a virtual Ventoy stick on 32-bit UEFI,
# like the real tablets. PORT: SSH port (2223).
#   tests/qemu-drums.sh [workdir]        (~15 min; SKIP_INSTALL=1 reuses the installed disk in workdir)
set -euo pipefail
cd "$(dirname "$0")/.."
W=${1:-$(mktemp -d)}; mkdir -p "$W"
ISO=out/tablet-installer-test.iso
[ -f "$ISO" ] || ./build.sh --test
CODE=/usr/share/OVMF/OVMF_CODE_4M.fd VARS=/usr/share/OVMF/OVMF_VARS_4M.fd MEDIA=(-cdrom "$ISO") PORT=${PORT:-2223}
if [ -n "${OVMF32:-}" ]; then CODE=$OVMF32/OVMF32_CODE_4M.fd VARS=$OVMF32/OVMF32_VARS_4M.fd; fi
if [ -n "${VENTOY:-}" ] && [ -z "${SKIP_INSTALL:-}" ]; then
    tests/ventoy-stick.sh "$VENTOY" "$ISO" "$W/stick.img"
    MEDIA=(-device qemu-xhci -drive if=none,id=st,format=raw,snapshot=on,file="$W/stick.img" -device usb-storage,drive=st,bootindex=1)
fi
[ -n "${SKIP_INSTALL:-}" ] || { cp "$VARS" "$W/vars.fd"; rm -f "$W/disk.img"; truncate -s 29G "$W/disk.img"; }
Q=(qemu-system-x86_64 -enable-kvm -cpu host -m 2048 -smp 4 -machine q35
   -drive if=pflash,format=raw,readonly=on,file="$CODE"
   -drive if=pflash,format=raw,file="$W/vars.fd"
   -drive if=virtio,format=raw,cache=unsafe,file="$W/disk.img"
   -netdev user,id=n0,hostfwd=tcp:127.0.0.1:"$PORT"-:22 -device virtio-net-pci,netdev=n0,mac=52:54:00:ab:cd:ef,addr="${NIC_SLOT:-0x10}")   # fixed slot: same interface name with more devices
if [ -z "${SKIP_INSTALL:-}" ]; then
    echo "== install (unattended; QEMU exits when the installer reboots)"
    # clock 8 hours slow, like the real tablet on 2026-12-30: the installer must fix it or apt refuses the updates
    timeout 3600 "${Q[@]}" -rtc base="$(date -u -d '8 hours ago' +%Y-%m-%dT%H:%M:%S)" -display none -monitor none -qmp unix:"$W/qmp",server,nowait "${MEDIA[@]}" -no-reboot
fi
echo "== first boot (portrait 800x1280 panel, touchscreen, sound card)"
"${Q[@]}" -vga none -device virtio-gpu-pci,xres=800,yres=1280 -device virtio-multitouch-pci -display none -monitor none \
    -audiodev none,id=a0 -device intel-hda -device hda-output,audiodev=a0 -qmp unix:"$W/qmp",server,nowait &
QPID=$!
trap 'kill $QPID 2>/dev/null || true' EXIT
O=(-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=5 -o LogLevel=ERROR)
t() { ssh -p "$PORT" "${O[@]}" otos@127.0.0.1 "$@"; }
up() { for _ in $(seq 60); do t true 2>/dev/null && return; sleep 3; done; echo "no SSH" >&2; return 1; }
try() { local n=$1; shift; for _ in $(seq "$n"); do t "$@" >/dev/null 2>&1 && return; sleep 2; done; echo "FAILED: $*" >&2; return 1; }
up
t 'set -e
  test "$(hostname)" = drums && echo "hostname: drums (default line)"
  grep -q "XKBLAYOUT=\"us\"" /etc/default/keyboard && echo "keyboard: us"
  systemctl is-enabled wifi-watchdog && echo "Wi-Fi watchdog: on from the first boot"
  test "$(cat /etc/tablet-roles)" = drums && echo "roles: drums"
'
echo "waiting for the role and its restart ..."
try 300 'test -e /var/lib/tablet/done/all && systemctl is-active drums-screen drums-app.timer'
t 'set -e
  echo "role finished, restarted; UEFI: $(cat /sys/firmware/efi/fw_platform_size)-bit"
  systemctl is-active --quiet avahi-daemon drums-screen drums-app.timer && echo "services: ok"
  dpkg -s firmware-intel-sound >/dev/null && echo "sound firmware: installed"'
[ -z "${SKIP_INSTALL:-}" ] || { t 'sudo tee /etc/systemd/system/drums-kiosk.service >/dev/null; sudo systemctl daemon-reload' < tablet/files/drums-kiosk.service; }   # newest unit on a reused disk
# QEMU has no 3D: software rendering only here
t 'printf "WLR_RENDERER_ALLOW_SOFTWARE=1\nWLR_RENDERER=pixman\nQT_QUICK_BACKEND=software\n" | sudo tee /etc/drums-kiosk.env >/dev/null'
echo "== the real app from GitHub (if it is published)"
if try 60 test -s /var/lib/tablet/drum-app.commit; then
    t 'time sudo systemctl restart drums-kiosk'
    try 15 "pgrep -u otos -f 'drumapp gui'"
    sleep 8
    try 1 "pgrep -u otos -f 'drumapp gui'" && echo "real app: running"
    python3 tests/qmp.py "$W/qmp" shot "$W/1-real-app.png"
fi
echo "== the stand-in app arrives"
G=$(mktemp -d); cp -R tests/standin/. "$G"
git -C "$G" init -q -b main; git -C "$G" add -A; git -C "$G" -c user.name=t -c user.email=t@t commit -qm standin
tar -C "$G" -c . | t 'sudo mkdir -p /opt/standin && sudo tar -x --warning=no-timestamp --no-same-owner -C /opt/standin'
rm -rf "$G"
t 'sudo sed -i "s|^REPO=.*|REPO=/opt/standin|" /etc/drums.conf
   rm -f /tmp/standin.log; sudo systemctl start drums-app.service'
checks() {
    try 30 systemctl is-active drums-kiosk
    try 30 'grep -q "size 1280x800" /tmp/standin.log' && echo "rotated: the app sees 1280x800"
    try 15 'grep -q "audio PlayingState" /tmp/standin.log && grep -q RUNNING /proc/asound/card*/pcm*p/sub*/status' && echo "sound: Qt -> PipeWire -> ALSA running"
    sleep 2
    python3 tests/qmp.py "$W/qmp" tap 0.1 0.2
    try 5 'tail -1 /tmp/standin.log | grep -qE "touch 12[78],1(59|60)"' && echo "touch: 0.1,0.2 of the panel -> $(t 'tail -1 /tmp/standin.log')"
}
checks
python3 tests/qmp.py "$W/qmp" shot "$W/2-app.png"
t 'grep -q "args gui --fullscreen" /tmp/standin.log; XDG_RUNTIME_DIR=/run/user/1000 wpctl get-volume @DEFAULT_AUDIO_SINK@'
echo "== crash"
t 'rm /tmp/standin.log; pkill -KILL -f bin/drumapp'
checks
echo "== reboot"
t 'sudo rm -f /tmp/standin.log; sudo reboot' || true
sleep 10; up
checks
python3 tests/qmp.py "$W/qmp" shot "$W/3-after-reboot.png"
t 'systemctl --failed --no-legend'
echo "== PASS (screenshots in $W)"
t 'sudo -n poweroff' || true
