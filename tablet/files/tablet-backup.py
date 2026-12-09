#!/usr/bin/env python3
"""tablet-backup: encrypted restic backup of the tablet's home straight to the desktop (sftp), about once a day.

  tablet-backup            back up if the last one is older than ~a day and the desktop is reachable (the timer)
  tablet-backup now        back up now
  tablet-backup restic ... run restic on the backup (snapshots, ls latest, restore, ...)

Config: /etc/tablet-backup.conf (REPO, PATHS, EXCLUDE; see the role). Password: ~/.config/tablet-backup/password
(keep a copy off the tablet: without it the backup can't be read). The desktop is reached as `desktop` in
~/.ssh/config with the tablet's own key, which the desktop only allows for sftp.
Runs as the tablet's user (tablet-backup.service, hourly timer). Keeps 7 daily, 8 weekly, 12 monthly snapshots.
"""
import os
import subprocess
import sys
import time

CONF = "/etc/tablet-backup.conf"
HOME = os.path.expanduser("~")
PASSWORD = HOME + "/.config/tablet-backup/password"
STATE = HOME + "/.local/state/tablet-backup/last"
DAY = 86400
EVERY = 20 * 3600            # back up when the last one is older than this
PRUNE_EVERY = 7 * DAY
KEEP = ["--keep-daily", "7", "--keep-weekly", "8", "--keep-monthly", "12"]
SSH = ["-o", "sftp.args=-o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=20 -o ServerAliveCountMax=6"]


def read_conf(path=CONF):
    conf = {"REPO": "", "PATHS": HOME, "EXCLUDE": ""}
    try:
        for line in open(path):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                conf[k.strip()] = v.strip().strip('"')
    except FileNotFoundError:
        pass
    return conf["REPO"], conf["PATHS"].split(), conf["EXCLUDE"].split()


def read_state(path=STATE):
    """(time of the last backup, time of the last prune); 0 = never."""
    try:
        parts = open(path).read().split()
        return float(parts[0]), float(parts[1]) if len(parts) > 1 else 0.0
    except (FileNotFoundError, ValueError, IndexError):
        return 0.0, 0.0


def due(now, last, force=False):
    return force or now - last >= EVERY


def backup_args(paths, exclude):
    args = ["backup", "--one-file-system", "--exclude-caches", "--tag", "auto"]
    for e in exclude:
        args += ["--exclude", e]
    return args + paths


def log(msg):
    print(msg, flush=True)


def restic(repo, *args, check=True):
    env = dict(os.environ, RESTIC_REPOSITORY=repo, RESTIC_PASSWORD_FILE=PASSWORD, RESTIC_PROGRESS_FPS="0.01")
    return subprocess.run(["restic", *SSH, *args], env=env, check=check)


def reachable():
    return subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "desktop", "-s", "sftp"],
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          timeout=30).returncode == 0


def main(argv):
    repo, paths, exclude = read_conf()
    if not repo:
        log(f"no REPO in {CONF}: nothing to do")
        return 0
    if argv[:1] == ["restic"]:
        return restic(repo, *argv[1:], check=False).returncode
    now = time.time()
    last, pruned = read_state()
    if not due(now, last, force=argv[:1] == ["now"]):
        return 0
    try:
        ok = reachable()
    except subprocess.TimeoutExpired:
        ok = False
    if not ok:
        log("desktop not reachable (off, or the tablet's key isn't authorized there yet)")
        return 0
    if restic(repo, "cat", "config", check=False).returncode != 0:
        log(f"creating the repository {repo}")
        restic(repo, "init")
    restic(repo, *backup_args(paths, exclude))
    if now - pruned >= PRUNE_EVERY:
        restic(repo, "forget", "--prune", "--tag", "auto", *KEEP)
        pruned = now
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w") as f:
        f.write(f"{now} {pruned}\n")
    log("backup done")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
