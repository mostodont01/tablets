#!/bin/sh
# Role: encrypted restic backup of the tablet's home straight to the desktop, about once a day (tablet-backup).
#  - makes the tablet's own SSH key (~/.ssh/tablet-backup) and the backup password (~/.config/tablet-backup/password)
#  - the desktop must allow that key (sftp only): run scripts/authorize-desktop.sh <tablet> on the laptop once
#  - desktop: BACKUP_DESKTOP (user@host) in site.conf, or DESKTOP=user@host when running the role by hand
#  - repository sftp:desktop:/F:/Backups/<hostname>; settings in /etc/tablet-backup.conf
set -e
F=/usr/local/lib/tablet/files
U=otos
H=/home/$U
# user@host of the desktop: $DESKTOP, else BACKUP_DESKTOP from site.conf (written by build.sh)
[ -n "${DESKTOP:-}" ] || DESKTOP=$(cat $F/backup-desktop 2>/dev/null || true)
if [ -z "$DESKTOP" ]; then
    echo "backup role: no desktop (BACKUP_DESKTOP in site.conf), skipped"
    exit 0
fi

apt-get install -y restic

# Key, ssh host entry and password (kept when the role runs again)
sudo -u $U mkdir -p -m 700 $H/.ssh $H/.config/tablet-backup
[ -e $H/.ssh/tablet-backup ] || sudo -u $U ssh-keygen -q -t ed25519 -N "" -C "tablet-backup@$(hostname)" -f $H/.ssh/tablet-backup
if ! grep -q '^Host desktop$' $H/.ssh/config 2>/dev/null; then
    printf '\nHost desktop\n    HostName %s\n    User %s\n    IdentityFile ~/.ssh/tablet-backup\n    IdentitiesOnly yes\n    StrictHostKeyChecking accept-new\n    LogLevel ERROR\n' \
        "${DESKTOP#*@}" "${DESKTOP%@*}" | sudo -u $U tee -a $H/.ssh/config >/dev/null
    chmod 600 $H/.ssh/config
fi
if [ ! -s $H/.config/tablet-backup/password ]; then
    (umask 077; head -c 32 /dev/urandom | base64 > $H/.config/tablet-backup/password)
    chown $U:$U $H/.config/tablet-backup/password
fi

[ -e /etc/tablet-backup.conf ] || cat > /etc/tablet-backup.conf <<EOF
# tablet-backup settings
REPO=sftp:desktop:/F:/Backups/$(hostname)
PATHS=$H
# space-separated restic excludes (print-jobs, laptop-copy and github-mirror are copies of things backed up elsewhere)
EXCLUDE=$H/.cache $H/print-jobs $H/laptop-copy $H/github-mirror $H/**/.venv $H/**/__pycache__
EOF

install -m 755 $F/tablet-backup.py /usr/local/lib/tablet/tablet-backup.py
ln -sf /usr/local/lib/tablet/tablet-backup.py /usr/local/bin/tablet-backup
install -m 644 $F/tablet-backup.service $F/tablet-backup.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now tablet-backup.timer
