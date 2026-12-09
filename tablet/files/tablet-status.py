#!/usr/bin/env python3
"""tablet-status: status page on the tablet's screen (tty2): network, battery, services, backups, system.

It is the console you see when the screen is on (type the PIN, see tablet-screen). Enter switches to the shell on
tty1 (Alt+F2 comes back); q does the same. Refreshes every 5 s. Runs as root (tablet-status.service on tty2).
Services to show: SERVICES in /etc/tablet-status.conf (space-separated; missing ones are left out).
"""
import curses
import glob
import json
import os
import shutil
import socket
import subprocess
import sys
import time

CONF = "/etc/tablet-status.conf"
USER_HOME = "/home/otos"
SERVICES = ("tailscaled wifi-watchdog battery-care tablet-screen hexcad-serve prusa-workbench-viewer plum-hub "
            "tablet-backup.timer github-mirror.timer")
REFRESH = 5
DAY = 86400


# ---------- collecting (everything tolerant: a missing file is just "?") ----------

def read(path, default=None):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


def run(*cmd, timeout=5):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def ago(seconds):
    """'5 min ago' style; None -> 'never'."""
    if seconds is None:
        return "never"
    s = int(seconds)
    if s < 90:
        return f"{s} s ago"
    if s < 90 * 60:
        return f"{s // 60} min ago"
    if s < 2 * DAY:
        return f"{s // 3600} h ago"
    return f"{s // DAY} days ago"


def duration(seconds):
    s = int(seconds)
    d, h, m = s // DAY, s % DAY // 3600, s % 3600 // 60
    return f"{d}d {h}h {m}m" if d else f"{h}h {m}m"


def wifi_signal(proc_wireless):
    """Link quality (0-70) of the first interface in /proc/net/wireless as percent, or None."""
    for line in proc_wireless.splitlines()[2:]:
        parts = line.split()
        if len(parts) > 2:
            try:
                return min(100, round(float(parts[2].rstrip(".")) / 70 * 100))
            except ValueError:
                return None
    return None


def ipv4(ip_addr_output):
    for line in ip_addr_output.splitlines():
        parts = line.split()
        if parts[:1] == ["inet"]:
            return parts[1].split("/")[0]
    return None


def tailscale(status_json):
    try:
        s = json.loads(status_json)
    except ValueError:
        return {"state": "?", "ip": None, "peers": 0}
    ips = s.get("Self", {}).get("TailscaleIPs") or [None]
    peers = sum(1 for p in (s.get("Peer") or {}).values() if p.get("Online"))
    return {"state": s.get("BackendState", "?"), "ip": ips[0], "peers": peers}


def watchdog(state):
    """'/run/wifi-watchdog.state' = 'up <since>' or 'down <since>'."""
    parts = (state or "").split()
    if len(parts) == 2 and parts[0] in ("up", "down"):
        try:
            return parts[0], float(parts[1])
        except ValueError:
            pass
    return None, None


def battery(state):
    """'/run/battery-care.state' = '<hold|charge> <percent> <uV> <status>'."""
    parts = (state or "").split()
    if len(parts) >= 4:
        try:
            return {"mode": parts[0], "percent": int(parts[1]), "volts": int(parts[2]) / 1e6, "status": parts[3]}
        except ValueError:
            pass
    return None


def collect(now=None):
    now = now or time.time()
    info = {"now": now, "host": socket.gethostname()}
    info["uptime"] = float((read("/proc/uptime", "0") or "0").split()[0])
    info["load"] = (read("/proc/loadavg", "?") or "?").split()[0]
    mem = dict(l.split(":", 1) for l in (read("/proc/meminfo", "") or "").splitlines() if ":" in l)
    try:
        total, avail = int(mem["MemTotal"].split()[0]), int(mem["MemAvailable"].split()[0])
        info["mem"] = (total - avail) / total * 100
    except (KeyError, ValueError, ZeroDivisionError):
        info["mem"] = None
    du = shutil.disk_usage("/")
    info["disk"] = (du.used / du.total * 100, du.free / 1e9)
    temps = [int(t) / 1000 for t in (read(p) for p in glob.glob("/sys/class/thermal/thermal_zone*/temp")) if t and t.isdigit()]
    info["temp"] = max(temps) if temps else None
    info["reboot"] = os.path.exists("/run/reboot-required")
    info["ssid"] = run("/sbin/iwgetid", "-r") or None
    info["signal"] = wifi_signal(read("/proc/net/wireless", "") or "")
    info["ip"] = ipv4(run("ip", "-4", "addr", "show", "wlan0"))
    info["net"] = watchdog(read("/run/wifi-watchdog.state"))
    info["ts"] = tailscale(run("tailscale", "status", "--json"))
    info["bat"] = battery(read("/run/battery-care.state"))
    names = (read(CONF, "") or "").split("SERVICES=", 1)[-1].strip().strip('"').split() if read(CONF) else SERVICES.split()
    info["services"] = []
    for name in names:
        unit = name if "." in name else name + ".service"
        if run("systemctl", "list-unit-files", unit, "--no-legend"):
            info["services"].append((name, run("systemctl", "is-active", unit) or "inactive"))
    last = read(USER_HOME + "/.local/state/tablet-backup/last")
    info["backup"] = now - float(last.split()[0]) if last else None
    snaps = glob.glob(USER_HOME + "/laptop-copy/snapshots/*")
    info["copy"] = now - max(os.path.getmtime(p) for p in snaps) if snaps else None
    mirrors = glob.glob(USER_HOME + "/github-mirror/*.git")
    info["mirror"] = (len(mirrors), now - max(os.path.getmtime(m + "/FETCH_HEAD") if os.path.exists(m + "/FETCH_HEAD")
                                                else os.path.getmtime(m) for m in mirrors) if mirrors else None)
    return info


# ---------- rendering: list of (text, level) lines; level ok / warn / bad / head / dim ----------

def render(info):
    L = []
    add = lambda text, level="": L.append((text, level))
    add(f"{info['host']}   {time.strftime('%a %d.%m.%Y  %H:%M', time.localtime(info['now']))}   "
        f"up {duration(info['uptime'])}", "head")
    add("")

    add("NETWORK", "head")
    state, since = info["net"]
    if state == "up":
        add(f"  internet   ok (since {ago(info['now'] - since)})", "ok")
    elif state == "down":
        add(f"  internet   DOWN for {duration(info['now'] - since)}: the watchdog is fixing it", "bad")
    else:
        add("  internet   ? (wifi-watchdog not running)", "warn")
    sig = f", signal {info['signal']} %" if info["signal"] is not None else ""
    add(f"  wi-fi      {info['ssid'] or 'not connected'}{sig}", "ok" if info["ssid"] else "bad")
    add(f"  address    {info['ip'] or 'none'}", "ok" if info["ip"] else "bad")
    ts = info["ts"]
    add(f"  tailscale  {ts['state']}  {ts['ip'] or ''}  ({ts['peers']} devices online)",
        "ok" if ts["state"] == "Running" else "bad")
    add("")

    add("BATTERY", "head")
    b = info["bat"]
    if b:
        mode = "holding at 70-80 % (input limited)" if b["mode"] == "hold" else "charging normally"
        add(f"  {b['percent']} %   {b['volts']:.2f} V   {b['status'].lower()}   {mode}", "ok" if b["percent"] >= 30 else "bad")
    else:
        add("  ? (battery-care not running)", "warn")
    add("")

    add("SERVICES", "head")
    for name, state in info["services"]:
        add(f"  {'●' if state == 'active' else '✗'} {name:24} {state}", "ok" if state == "active" else "bad")
    add("")

    add("BACKUPS", "head")
    for label, age, limit in (("tablet -> desktop", info["backup"], 3 * DAY), ("laptop copy here", info["copy"], 3 * DAY)):
        add(f"  {label:20} {ago(age)}", "ok" if age is not None and age < limit else "warn")
    if info["mirror"]:
        n, age = info["mirror"]
        add(f"  {'github mirror':20} {n} repos, {ago(age)}", "ok" if age < 2 * DAY else "warn")
    else:
        add(f"  {'github mirror':20} never", "warn")
    add("")

    add("SYSTEM", "head")
    used, free = info["disk"]
    mem = f"{info['mem']:.0f} %" if info["mem"] is not None else "?"
    temp = f"{info['temp']:.0f} °C" if info["temp"] is not None else "?"
    add(f"  load {info['load']}   memory {mem}   disk {used:.0f} % ({free:.1f} GB free)   {temp}",
        "ok" if free > 2 else "bad")
    if info["reboot"]:
        add("  updates installed that need a reboot (sudo reboot)", "warn")
    add("")
    add("Enter: shell (tty1)    Alt+F2: back here", "dim")
    return L


# ---------- screen ----------

def draw(scr, lines):
    scr.erase()
    h, w = scr.getmaxyx()
    colors = {"ok": curses.color_pair(1), "warn": curses.color_pair(2), "bad": curses.color_pair(3) | curses.A_BOLD,
              "head": curses.A_BOLD, "dim": curses.A_DIM, "": 0}
    for y, (text, level) in enumerate(lines[:h - 1]):
        try:
            scr.addstr(y + 1, 2, text[:w - 3], colors.get(level, 0))
        except curses.error:
            pass
    scr.refresh()


def loop(scr):
    curses.curs_set(0)
    curses.start_color()
    curses.init_pair(1, curses.COLOR_GREEN, curses.COLOR_BLACK)
    curses.init_pair(2, curses.COLOR_YELLOW, curses.COLOR_BLACK)
    curses.init_pair(3, curses.COLOR_RED, curses.COLOR_BLACK)
    scr.timeout(REFRESH * 1000)
    while True:
        try:
            draw(scr, render(collect()))
        except Exception as e:          # never die on a bad reading: show it instead
            scr.erase()
            scr.addstr(1, 2, f"tablet-status error: {e}"[:100])
            scr.refresh()
        k = scr.getch()
        if k in (10, 13, ord("q")):
            subprocess.run(["chvt", "1"])


def main():
    if "--once" in sys.argv:            # print the page as text (e.g. over SSH)
        for text, _ in render(collect()):
            print(text)
        return 0
    subprocess.run(["chvt", "2"])
    curses.wrapper(loop)
    return 0


if __name__ == "__main__":
    sys.exit(main())
