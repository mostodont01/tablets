#!/usr/bin/env bash
# Allow a tablet's backup key on the desktop (Windows OpenSSH), sftp only, then start its first backup.
#   scripts/authorize-desktop.sh <tablet> [desktop]      e.g. scripts/authorize-desktop.sh server
# Runs on the laptop (needs ssh to both). Safe to run again: a key that is already there is not added twice.
# With --wait it retries every 10 min until the desktop is reachable (for a desktop that is off).
set -euo pipefail
WAIT=0
[ "${1:-}" = --wait ] && { WAIT=1; shift; }
TABLET=${1:?usage: $0 [--wait] <tablet> [desktop]}
DESKTOP=${2:-desktop}

until ssh -o BatchMode=yes -o ConnectTimeout=10 "$DESKTOP" "echo ok" >/dev/null 2>&1; do
    [ $WAIT = 1 ] || { echo "$DESKTOP not reachable" >&2; exit 1; }
    sleep 600
done

KEY=$(ssh -o BatchMode=yes "$TABLET" 'cat ~/.ssh/tablet-backup.pub')
LINE="restrict,command=\"internal-sftp\" $KEY"
# Admins' keys live in C:\ProgramData\ssh\administrators_authorized_keys (Windows OpenSSH), others in ~\.ssh
PS=$(cat <<PSEOF
\$line = '$LINE'
\$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator) -or ((net localgroup administrators) -match "^\$env:USERNAME\$")
if (\$admin) { \$f = "\$env:ProgramData\\ssh\\administrators_authorized_keys" } else { \$f = "\$HOME\\.ssh\\authorized_keys"; New-Item -ItemType Directory -Force "\$HOME\\.ssh" | Out-Null }
\$key = (\$line -split ' ')[-2]
if ((Test-Path \$f) -and (Select-String -Path \$f -SimpleMatch \$key -Quiet)) { "already there: \$f" }
else { Add-Content -Path \$f -Value \$line -Encoding ascii; "added to \$f" }
New-Item -ItemType Directory -Force 'F:\\Backups' | Out-Null
PSEOF
)
ENC=$(printf '%s' "$PS" | iconv -t UTF-16LE | base64 -w0)
ssh -o BatchMode=yes "$DESKTOP" "powershell -NoProfile -NonInteractive -EncodedCommand $ENC"

ssh -o BatchMode=yes "$TABLET" 'ssh -o BatchMode=yes -o ConnectTimeout=10 desktop -s sftp </dev/null >/dev/null && echo "tablet reaches the desktop (sftp)"'
ssh -o BatchMode=yes "$TABLET" 'sudo systemctl start --no-block tablet-backup.service' && echo "first backup started on $TABLET (journalctl -u tablet-backup)"
