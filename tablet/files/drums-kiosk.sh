#!/bin/sh
# Runs inside cage: turn the portrait panel to landscape, then start the app. The touchscreen itself is already
# landscape (1280x800) and cage doesn't rotate it, so the two match without any touch calibration.
. /etc/drums.conf
out=$(wlr-randr | awk '/^[^ ]/ { print $1; exit }')
[ -n "$out" ] && wlr-randr --output "$out" --transform "${TRANSFORM:-270}"
export QT_QPA_PLATFORM=wayland QT_WAYLAND_DISABLE_WINDOWDECORATION=1
exec /home/otos/.local/bin/drumapp gui --fullscreen
