#!/usr/bin/env python3
"""github-mirror: nightly `git clone --mirror` of every repository of a GitHub user, so the code survives without
GitHub (account lost, repo deleted by mistake, GitHub down).

Mirrors go to ~/github-mirror/<name>.git (bare; `git clone ~/github-mirror/x.git` to get a working copy).
Public repositories need nothing. Private ones need a read-only token in ~/.config/github-mirror/token (fine-grained,
this user's repositories, Contents: read-only); without it they're skipped. Repositories that disappear from GitHub
are kept (that's the point). Config: /etc/github-mirror.conf (USER=<github user>). Runs as the tablet's user
(github-mirror.timer, nightly).
"""
import base64
import json
import os
import subprocess
import sys
import urllib.request

CONF = "/etc/github-mirror.conf"
HOME = os.path.expanduser("~")
DEST = HOME + "/github-mirror"
TOKEN = HOME + "/.config/github-mirror/token"
API = "https://api.github.com"


def read_conf(path=CONF):
    try:
        for line in open(path):
            if line.strip().startswith("USER="):
                return line.split("=", 1)[1].strip().strip('"')
    except FileNotFoundError:
        pass
    return ""


def read_token(path=TOKEN):
    try:
        return open(path).read().strip()
    except FileNotFoundError:
        return ""


def repos_url(user, token):
    if token:   # the token's own user: includes private repositories
        return f"{API}/user/repos?affiliation=owner&per_page=100"
    return f"{API}/users/{user}/repos?type=owner&per_page=100"


def next_link(header):
    """The rel="next" URL from a GitHub Link header, or None."""
    for part in (header or "").split(","):
        if 'rel="next"' in part:
            return part[part.index("<") + 1:part.index(">")]
    return None


def pick(items, user):
    """(name, clone url) of the user's own repositories."""
    return [(r["name"], r["clone_url"]) for r in items if r.get("owner", {}).get("login", "").lower() == user.lower()]


def list_repos(user, token):
    url, out = repos_url(user, token), []
    while url:
        req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "github-mirror"})
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(req, timeout=60) as r:
            out += pick(json.load(r), user)
            url = next_link(r.headers.get("Link"))
    return out


def git(args, token):
    cmd = ["git"]
    if token:
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        cmd += ["-c", f"http.https://github.com/.extraHeader=Authorization: Basic {basic}"]
    return subprocess.run(cmd + args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                          env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))


def mirror(name, url, token, dest=DEST):
    path = f"{dest}/{name}.git"
    if os.path.isdir(path):
        r = git(["-C", path, "remote", "update", "--prune"], token)
    else:
        r = git(["clone", "--mirror", "--quiet", url, path], token)
    return r.returncode == 0, r.stderr.strip()


def main():
    user, token = read_conf(), read_token()
    if not user:
        print(f"no USER in {CONF}: nothing to do")
        return 0
    os.makedirs(DEST, exist_ok=True)
    repos = list_repos(user, token)
    failed = 0
    for name, url in repos:
        ok, err = mirror(name, url, token)
        if not ok:
            failed += 1
            print(f"{name}: {err}", flush=True)
    note = "" if token else " (public only: no token)"
    print(f"mirrored {len(repos) - failed}/{len(repos)} repositories{note}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
