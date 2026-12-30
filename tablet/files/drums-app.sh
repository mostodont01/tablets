#!/bin/sh
# Install or update the drum app from GitHub (drums-app.timer, every 5 minutes). Quietly does nothing while the
# repository or its tablet/install.sh isn't there yet, when it is up to date, and while a song is playing.
set -e
. /etc/drums.conf
SRC=/usr/local/src/drum-app
DONE=/var/lib/tablet/drum-app.commit
export GIT_TERMINAL_PROMPT=0

new=$(git ls-remote "$REPO" "refs/heads/$BRANCH" 2>/dev/null | cut -f1) || true
[ -n "$new" ] || { echo "not reachable or not published yet: $REPO"; exit 0; }
[ "$new" != "$(cat $DONE 2>/dev/null)" ] || exit 0
if grep -qs RUNNING /proc/asound/card*/pcm*p/sub*/status; then echo "a song is playing, updating later"; exit 0; fi

[ -d $SRC/.git ] || git init -q $SRC
git -C $SRC fetch -q --depth 1 "$REPO" "$BRANCH"
git -C $SRC checkout -q -f --detach FETCH_HEAD
git -C $SRC clean -fdq
if [ ! -f $SRC/tablet/install.sh ]; then echo "no tablet/install.sh in the repository yet"; exit 0; fi
echo "installing $(git -C $SRC rev-parse --short HEAD)"
cd $SRC
sh tablet/install.sh
git -C $SRC rev-parse HEAD > $DONE
systemctl restart drums-kiosk.service
