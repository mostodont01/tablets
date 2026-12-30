#!/bin/sh
# Runs inside cage: turn the portrait panel to landscape, then start the app. cage doesn't rotate the touchscreen;
# 61-tablet-touch.rules turns the VisionBook's (for TRANSFORM=270).
. /etc/drums.conf
out=$(wlr-randr | awk '/^[^ ]/ { print $1; exit }')
[ -n "$out" ] && wlr-randr --output "$out" --transform "${TRANSFORM:-270}"
export QT_QPA_PLATFORM=wayland QT_WAYLAND_DISABLE_WINDOWDECORATION=1
exec /home/otos/.local/bin/drumapp gui --fullscreen
