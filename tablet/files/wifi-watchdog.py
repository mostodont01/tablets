#!/usr/bin/env python3
"""wifi-watchdog: keep the tablet on Wi-Fi.

The Wi-Fi is set up with ifupdown + wireless-tools, which join the network once at boot and never again: when the
router drops the tablet (router restart, Wi-Fi blip) it stays offline until someone reboots it (2026-11-30: 9 days).

Every CHECK seconds it checks that wlan0 has an IPv4 address and the default gateway answers a ping. While that
fails it escalates, from the moment the Wi-Fi went down:
  after  1.5 min, then every 3 min   ifdown + ifup wlan0 (rejoin the network, new DHCP lease)
  after  6   min, then every 10 min  reload the Wi-Fi driver (r8723bs), then ifup
  after 30   min                     reboot (only if the tablet has been up for an hour, so no reboot loop
                                     while the router is off for a long time: at most one reboot an hour)
It also keeps Wi-Fi power saving off (the driver turns it back on when it rejoins).
Runs as root (systemd wifi-watchdog.service); logs to the journal.
"""
import os
import subprocess
import sys
import time

IFACE = "wlan0"
DRIVER = "r8723bs"
CHECK = 30
STEPS = (  # (action, first after seconds down, repeat every seconds)
    ("rejoin", 90, 180),
    ("reload", 360, 600),
    ("reboot", 1800, 600),
)
MIN_UPTIME_FOR_REBOOT = 3600
REBOOT = os.environ.get("WIFI_WATCHDOG_REBOOT", "1") != "0"    # 0 = never reboot (drums role: offline is fine)
STATE = "/run/wifi-watchdog.state"     # "up <since>" / "down <since>" (wall-clock seconds), for tablet-status


def log(msg):
    print(msg, flush=True)


def run(*cmd, timeout=60):
    try:
        return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(cmd, 1, str(e))


def gateway(route_output):
    """Default gateway from `ip -4 route show default`, or None."""
    for line in route_output.splitlines():
        parts = line.split()
        if parts[:1] == ["default"] and "via" in parts:
            return parts[parts.index("via") + 1]
    return None


class System:
    """The real tablet. Tests use a fake with the same methods."""

    def online(self):
        if "inet " not in run("ip", "-4", "addr", "show", IFACE).stdout:
            return False
        gw = gateway(run("ip", "-4", "route", "show", "default").stdout)
        if not gw:
            return False
        return any(run("ping", "-c1", "-W3", gw).returncode == 0 for _ in range(3))

    def powersave_off(self):
        run("/sbin/iwconfig", IFACE, "power", "off")

    def rejoin(self):
        run("ifdown", "--force", IFACE)
        run("ifup", IFACE, timeout=90)

    def reload(self):
        run("ifdown", "--force", IFACE)
        run("modprobe", "-r", DRIVER)
        time.sleep(2)
        run("modprobe", DRIVER)
        for _ in range(20):          # wait for wlan0 to come back
            if os.path.exists(f"/sys/class/net/{IFACE}"):
                break
            time.sleep(1)
        run("ifup", IFACE, timeout=90)

    def reboot(self):
        run("systemctl", "reboot")

    def uptime(self):
        with open("/proc/uptime") as f:
            return float(f.read().split()[0])


class Watchdog:
    def __init__(self, system, clock=time.monotonic, wall=time.time, state=STATE):
        self.sys, self.clock, self.wall, self.state = system, clock, wall, state
        self.down_since = None
        self.last = {}               # action -> time it last ran
        self.shown = None            # what the state file says: "up" / "down"

    def show(self, what):
        if what != self.shown:
            self.shown = what
            try:
                with open(self.state, "w") as f:
                    f.write(f"{what} {self.wall()}\n")
            except OSError:
                pass

    def check(self):
        """One check; returns the action taken (or None)."""
        now = self.clock()
        if self.sys.online():
            if self.down_since is not None:
                log(f"Wi-Fi back after {now - self.down_since:.0f} s")
                self.sys.powersave_off()
            self.down_since, self.last = None, {}
            self.show("up")
            return None
        if self.down_since is None:
            log("Wi-Fi down (no address or the gateway doesn't answer)")
            self.down_since = now
        self.show("down")
        down = now - self.down_since
        for action, first, every in reversed(STEPS):        # the strongest action that is due
            if down < first:
                continue
            if action in self.last and now - self.last[action] < every:
                continue
            if action == "reboot" and (not REBOOT or self.sys.uptime() < MIN_UPTIME_FOR_REBOOT):
                continue
            log(f"Wi-Fi down {down:.0f} s: {action}")
            self.last[action] = now
            for weaker, _, _ in STEPS:                      # a stronger action also counts as the weaker ones
                if weaker == action:
                    break
                self.last[weaker] = now
            getattr(self.sys, action)()
            self.sys.powersave_off()
            return action
        return None


def main():
    system = System()
    system.powersave_off()
    dog = Watchdog(system)
    while True:
        dog.check()
        time.sleep(CHECK)


if __name__ == "__main__":
    sys.exit(main())
