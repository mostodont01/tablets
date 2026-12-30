#!/bin/sh
# Stand-in for the drum app, only for tests/qemu-drums.sh: coloured corners, logs touches, plays a tone.
set -e
install -d -o otos -g otos /home/otos/.local /home/otos/.local/bin
install -m 755 -o otos -g otos tablet/standin.py /home/otos/.local/bin/drumapp
