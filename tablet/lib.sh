# Shared helpers for the tablet installer (POSIX sh: runs in the Debian installer's busybox and in tests).
# SYSROOT lets tests point the /sys and /dev lookups at a fake tree.

SYSROOT=${SYSROOT:-}

# True when the kernel command line asks to skip the "is this a tablet?" guard (QEMU tests).
tablet_forced() {
    grep -qw 'tablet.force=1' "${SYSROOT}/proc/cmdline" 2>/dev/null
}

# Print the internal disk to install to, or nothing when this doesn't look like a tablet.
# A tablet = a VisionBook (DMI product name) with an eMMC (mmcblkN with a bootN hardware partition).
# Disks are given as arguments (the installer's `list-devices disk`).
pick_disk() {
    product=$(cat "${SYSROOT}/sys/class/dmi/id/product_name" 2>/dev/null)
    for d in "$@"; do
        case $d in
            /dev/mmcblk[0-9]|/dev/mmcblk[0-9][0-9])
                if [ -e "${SYSROOT}${d}boot0" ]; then
                    case $product in *VisionBook*) echo "$d"; return 0 ;; esac
                fi ;;
        esac
    done
    if tablet_forced; then
        for d in "$@"; do
            case $d in /dev/sr*|/dev/loop*|/dev/sd*) continue ;; esac      # sd = the (virtual) USB stick
            echo "$d"; return 0
        done
    fi
    return 1
}

# Print "hostname roles..." for the first network interface whose MAC is in the hosts map.
# Map lines: <mac> <hostname> [role...]   (# comments allowed).
# Tablets not listed get the "*" line if there is one, else "tab-<last 4 hex digits of the first MAC>" and no roles.
pick_host() {
    map=$1
    first=
    for f in "${SYSROOT}"/sys/class/net/*/address; do
        [ -r "$f" ] || continue
        case $f in */lo/address) continue ;; esac
        mac=$(tr 'A-F' 'a-f' < "$f")
        [ "$mac" = "00:00:00:00:00:00" ] && continue
        [ -n "$first" ] || first=$mac
        if [ -r "$map" ]; then
            line=$(grep -v '^[[:space:]]*#' "$map" | tr 'A-F' 'a-f' | awk -v m="$mac" '$1 == m { $1 = ""; sub(/^ /, ""); print; exit }')
            if [ -n "$line" ]; then echo "$line"; return 0; fi
        fi
    done
    if [ -r "$map" ]; then
        line=$(awk '$1 == "*" { $1 = ""; sub(/^ /, ""); sub(/ *#.*/, ""); print; exit }' "$map")
        if [ -n "$line" ]; then echo "$line"; return 0; fi
    fi
    [ -n "$first" ] || first=00:00
    echo "tab-$(echo "$first" | tr -d ':' | tail -c 5)"
}

# "Wed, 30 Dec 2026 15:04:35 GMT" -> "2026-12-30 15:04:35" (what busybox date -s takes); fails on anything else.
http_date() {
    echo "$1" | tr -d '\r' | awk '{
        m = index("JanFebMarAprMayJunJulAugSepOctNovDec", $3)
        if (NF != 6 || !m || $2 !~ /^[0-9]+$/ || $4 !~ /^20[0-9][0-9]$/ || $5 !~ /^[0-9][0-9]:[0-9][0-9]:[0-9][0-9]$/) exit 1
        printf "%s-%02d-%02d %s\n", $4, (m + 2) / 3, $2, $5 }'
}

# Wait for the Debian mirror and set the clock from its answer. A clock that is hours off (a tablet that ran Windows,
# or a flat battery) makes apt reject the package lists: "Not live until ...".
wait_online() {
    tries=${1:-20}
    while [ "$tries" -gt 0 ]; do
        header=$(wget -S --spider -T 5 -t 1 http://deb.debian.org/debian/dists/trixie/Release 2>&1 | sed -n 's/^ *[Dd]ate: *//p' | tail -n 1)
        if now=$(http_date "$header"); then
            if date -u -s "$now" >/dev/null; then
                hwclock -w -u 2>/dev/null || true
                logger -t tablet "clock set to $now UTC"
            fi
            return 0
        fi
        tries=$((tries - 1))
        sleep "${ONLINE_PAUSE:-3}"
    done
    return 1
}
