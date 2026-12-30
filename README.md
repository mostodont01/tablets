# tablets

Unattended Debian 13 installer for the old **Umax VisionBook 9Wi Pro** tablets (Atom x5-Z8350, 2 GB RAM, 32 GB eMMC,
32-bit UEFI, Realtek rtl8723bs SDIO Wi-Fi). Boot it from the Ventoy stick and walk away: it erases the eMMC, installs
Debian, sets the tablet up like the first tablet (`server`) and reboots into the finished system, then the first boot installs the
tablet's roles (e.g. the HexCAD build store).

## What a tablet gets

- Debian 13 (console only), `en_US.UTF-8`, US (QWERTY) keyboard, `Europe/Prague`, NTP
- Partitions like the first tablet (own recipe): 1 GB EFI system partition, ext4 root, 1.5 GB swap; GRUB for 32-bit UEFI, also installed
  as `EFI/BOOT/BOOTIA32.EFI`
- Console turned for the portrait panel (`fbcon=rotate:1`), auto-login of `otos` on tty1
- User `otos` (uid 1000) with a locked password: SSH key only (no passwords, no root login), `sudo` without a password
- Wi-Fi from `site.conf`, Realtek/Intel firmware, `sudo curl git htop wireless-tools`
- Hostname + roles from `hosts.map` by the Wi-Fi MAC. A line with `*` instead of a MAC is the default for tablets that
  aren't listed, so a new one needs no editing (without that line: `tab-<last 4 hex of the MAC>`, no roles)
- Roles (`tablet/roles/<role>.sh`) run once on the first boot with network (`tablet-firstboot.service`, retried every
  minute until they succeed):
  - `tailscale`: installs Tailscale and joins the tailnet under the tablet's hostname. Joining by itself needs
    `TS_AUTHKEY` in `site.conf` (make a **one-use** key in the Tailscale admin console: it ends up inside the ISO
    on the stick; the tablet deletes it after joining). Without a key: `sudo tailscale up` once on the tablet.
    List it first, so the roles after it can use `tailscale serve`.
  - `hexcad`: HexCAD build store, `hexcad serve` on port 8770 as the systemd service `hexcad-serve`; with Tailscale
    also its phone app over HTTPS (`tailscale serve` → `https://<host>.<tailnet>.ts.net`)
  - `drums`: practice tablet at the drum kit, running the [drum app](https://github.com/mostodont01/drum-app) full screen
    - kiosk (`drums-kiosk`): cage on tty7 as `otos`, starts at boot, restarts after a crash. Only the display is turned
      (`TRANSFORM` in `/etc/drums.conf`): the touchscreen is turned to match by `61-tablet-touch.rules`. Ctrl+Alt+F1 / F7: console / app
    - app (`drums-app.timer`, every 5 min): fetches `main` and runs its `tablet/install.sh` as root when there is a new
      commit, never while a song plays. The tablet can be installed before the app exists: it waits for it
    - sound: headphone jack through Intel's SST firmware, UCM and PipeWire; first-use volume 60 %; HDMI audio off
    - restarts once by itself when the role is done, then installs and starts the app
    - screen off after 15 min without touch, keys or sound (`drums-screen`); the waking touch isn't passed to the app
    - songs in `/home/otos/drum-library` (rsync), found as `drums.local`; Wi-Fi watchdog without the reboot step; the
      cover doesn't suspend it, the power button shuts it down
  - `server`: always on, for a tablet that lives closed in a corner:
    - never sleeps or powers off by itself: lid, power/sleep buttons and idle are ignored, sleep targets masked
      (`sudo poweroff` still works; holding the power button ~10 s still cuts power in hardware)
    - Wi-Fi watchdog (`wifi-watchdog`), so it stays reachable: ifupdown joins the Wi-Fi only once at boot, so after a
      router restart the tablet used to stay offline until rebooted. Every 30 s it checks for an address + a gateway
      ping; while down it rejoins (after 1.5 min, every 3 min), reloads the driver (after 6 min, every 10 min) and
      reboots (after 30 min, at most once an hour). Also keeps Wi-Fi power saving off. Log: `journalctl -u wifi-watchdog`
    - screen off (`tablet-screen`): type **123** on the keyboard to turn it on; it goes off again after 5 minutes
      without a key press. While it's off the keyboard is grabbed, so the PIN never reaches the console. PIN and
      timeout in `/etc/tablet-screen.conf`. Over SSH: `tabscreen on | off | status`
    - battery care (`battery-care`, AXP288 tablets): an old Li-ion kept full all day ages and can swell, so the battery
      is held between 70 and 80 %: charge voltage 4.10 V (a ~85-90 % ceiling on its own), and at 80 % the charger's
      input limit drops to 100 mA, less than the tablet uses (it then drains ~96 mA, ~5 h from 80 to 70 %); below
      30 % or on stop it always charges normally. Hourly health log `/var/log/battery-care.csv`; `/etc/battery-care.conf`
    - status page on the screen (`tablet-status`, a curses page on tty2): what you see after typing the PIN:
      internet (from the watchdog), Wi-Fi, Tailscale, battery, services, backups, GitHub mirror, load / disk /
      temperature, pending reboot; green / orange / red. Enter switches to the shell on tty1, Alt+F2 comes back.
      Over SSH: `tablet-status --once`
    - automatic updates (`unattended-upgrades`): Debian security updates + Tailscale, no automatic reboots
      (a new kernel loads at the next reboot)
  - `backup`: encrypted restic backup of `/home/otos` straight to the desktop (`sftp:desktop:/F:/Backups/<hostname>`),
    about once a day (timer tries hourly; keeps 7 daily, 8 weekly, 12 monthly). Needs `BACKUP_DESKTOP="user@host"` in
    `site.conf`. The tablet makes its own key and password (`~/.config/tablet-backup/password`: keep a copy off the
    tablet). Allow the key on the desktop once, from the laptop: `scripts/authorize-desktop.sh [--wait] <tablet>`
    (sftp only, no shell; `--wait` retries until the desktop is on). Settings in `/etc/tablet-backup.conf`; by hand:
    `tablet-backup now`, `tablet-backup restic snapshots`, `journalctl -u tablet-backup`
  - `github-mirror`: nightly `git clone --mirror` of every repository of `GITHUB_USER` (site.conf) into
    `~/github-mirror/<name>.git`, so the code survives without GitHub; repositories deleted on GitHub are kept. Public
    ones need nothing; for private ones put a read-only fine-grained token (Contents: read) in
    `~/.config/github-mirror/token`. Log: `journalctl -u github-mirror`

## When an install gets stuck

- **SSH into the installer:** it starts an SSH server right before partitioning, for the key from `site.conf` only:
  `ssh root@<address>` (the address is in the router's list). The new system is under `/target`, the log is
  `/var/log/syslog`. Before that point, on the tablet: Alt+F2, then `sh /cdrom/tablet/rescue-ssh.sh`.
- **No internet:** the installer stops before it erases anything ("Failed to run preseeded command"). Fix the Wi-Fi
  with "Configure the network" in the installer's main menu, then choose "Partition disks" to go on.
- **Clock:** set from the Debian mirror before partitioning. A clock that is hours behind makes apt refuse the package
  lists ("Not live until ...").
- **Wi-Fi name:** `netcfg/wireless_show_essids select manual` in the generated `site.cfg` is what makes the installer
  use the name from `site.conf`; without it, it joins the first network in its list.

## Safety

The installer only erases a disk when the machine is a **VisionBook** (DMI product name) and the disk is an **eMMC**
(`mmcblkN` with a `bootN` hardware partition). Anywhere else, `tablet/pick-disk.sh` stops it before partitioning with
an error, so booting the stick on another computer erases nothing. (The QEMU test ISO lifts this with `tablet.force=1`.)

## Build

```sh
cp site.conf.example site.conf      # Wi-Fi name / password, SSH key   (not committed)
cp hosts.map.example hosts.map      # MAC -> hostname + roles          (not committed)
./build.sh                          # -> out/tablet-installer.iso
./build.sh --ventoy /run/media/$USER/Ventoy   # also copy it to the stick and make it Ventoy's default entry (5 s)
```

`build.sh` remasters the stock netinst ISO (`~/Downloads/tablet-boot/debian-13.8.0-amd64-netinst.iso` by default):
it adds `/tablet` (preseed + scripts) and puts a **Tablet auto-install** entry on top of the ISO's GRUB menu with a 5 s
timeout. The stock entries stay below it.

With `--ventoy` the stick boots the tablet installer by itself after 5 s, so nothing has to be pressed on the tablet.
After an install, unplug the stick when the tablet restarts, so it can't start installing again.
On other computers press a key in Ventoy's menu to pick something else (and the guard above stops the installer
anyway).

Find a tablet's Wi-Fi MAC: `cat /sys/class/net/wlan0/address` (or the installer's log).

## Tests

```sh
uv run --with pytest pytest -q tests      # unit tests: disk guard, hostname map, GRUB/Ventoy/Wi-Fi config (CI)
tests/qemu-install.sh ~/.cache/tablets-qemu   # end to end: unattended install in QEMU (UEFI, virtio disk),
                                              # then boots it and checks SSH, sudo, hostname and the hexcad role
tests/qemu-drums.sh ~/.cache/tablets-qemu-drums   # an unlisted tablet with the drums role: the real app from
                                              # GitHub, then a stand-in: rotation, touch, sound path, crash, reboot
# the same over the tablets' real path, a (virtual) Ventoy stick on 32-bit UEFI; needs mtools, a Ventoy release folder
# and OVMF32_CODE_4M.fd + OVMF32_VARS_4M.fd (Debian's ovmf-ia32 package):
VENTOY=~/Downloads/tablet-boot/ventoy-1.1.18 OVMF32=<folder> tests/qemu-drums.sh ~/.cache/tablets-qemu-v32
```

The QEMU tests need KVM; `qemu-install.sh` needs `52:54:00:12:34:56 tabtest hexcad` in `hosts.map`, and takes ~15-25 min (downloads packages). Last runs: hexcad PASS 2026-11-26; drums over the virtual Ventoy stick on 32-bit UEFI PASS 2026-12-30.
They run the 64-bit UEFI path and can't check the real sound chip, touchscreen or Wi-Fi; the tablets' 32-bit UEFI was only tested by hand with the stock installer.

## Add a role

Write `tablet/roles/<name>.sh` (runs as root on the first boot, network up; exit non-zero to be retried), add the
name after the tablet's hostname in `hosts.map`, rebuild. On an installed tablet: add it to `/etc/tablet-roles` and
`sudo systemctl start tablet-firstboot` (after removing `/var/lib/tablet/done/all`).

## Laptop copy on the server tablet

`scripts/laptop-copy` (linked as `~/.local/bin/laptop-copy`, user timer `scripts/laptop-copy.{service,timer}`): a
second, daily copy of the laptop's irreplaceable work on `server` (`~/laptop-copy`, restic over sftp). The full laptop
backup (~50 GB) lives on the desktop and the tablet has ~20 GB, so it copies only `include-local` + `include-tablet`
from `~/.config/laptop-backup` (work that isn't on GitHub), with laptop-backup's excludes and password. Skips metered
connections and a tablet with less than 5 GB free. `laptop-copy restic snapshots` to look at it.

