#!/bin/sh
# Role: nightly mirror of a GitHub user's repositories in ~/github-mirror (github-mirror).
#  - user: GITHUB_USER in site.conf (written by build.sh), or GITHUB_USER=<user> when running the role by hand
#  - private repositories: put a read-only fine-grained token in ~otos/.config/github-mirror/token
set -e
F=/usr/local/lib/tablet/files
[ -n "${GITHUB_USER:-}" ] || GITHUB_USER=$(cat $F/github-user 2>/dev/null || true)
if [ -z "$GITHUB_USER" ]; then
    echo "github-mirror role: no GITHUB_USER in site.conf, skipped"
    exit 0
fi
apt-get install -y git
[ -e /etc/github-mirror.conf ] || printf '# github-mirror settings\nUSER=%s\n' "$GITHUB_USER" > /etc/github-mirror.conf
sudo -u otos mkdir -p -m 700 /home/otos/.config/github-mirror
install -m 755 $F/github-mirror.py /usr/local/lib/tablet/github-mirror.py
install -m 644 $F/github-mirror.service $F/github-mirror.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now github-mirror.timer
