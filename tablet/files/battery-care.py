#!/usr/bin/env python3
"""battery-care: keep an always-plugged-in tablet's old Li-ion battery between LOW and HIGH percent.

The AXP288 charger can't stop at a percentage, so:
  - charge voltage lowered to CV (4.10 V instead of 4.20 V): a ceiling of ~85-90 % even if this service stops
  - at HIGH % the charger's input current limit drops to 100 mA, which is less than the tablet uses (measured
    2026-12-09: the battery then gives ~96 mA, ~10 h from 100 to 80 %); at LOW % it goes back to normal and charges
  - below SAFE % or when anything can't be read: always normal (never let the tablet run flat)
On stop the normal limit is restored. Every hour a line goes to /var/log/battery-care.csv (time, %, V, charge,
full charge) to follow the battery's health. State for the status screen: /run/battery-care.state.
Config: /etc/battery-care.conf (LOW=70, HIGH=80, CV=4100000). Runs as root (battery-care.service).
"""
import os
import signal
import sys
import time

CONF = "/etc/battery-care.conf"
CHARGER = "/sys/class/power_supply/axp288_charger"
GAUGE = "/sys/class/power_supply/axp288_fuel_gauge"
LOG = "/var/log/battery-care.csv"
STATE = "/run/battery-care.state"
HOLD_LIMIT = 100000           # uA: less than the tablet draws, so the battery slowly discharges
SAFE = 30
CHECK = 60
LOG_EVERY = 3600


def read_conf(path=CONF):
    conf = {"LOW": "70", "HIGH": "80", "CV": "4100000", "NORMAL_LIMIT": "2000000"}
    try:
        for line in open(path):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                conf[k.strip()] = v.strip().strip('"')
    except FileNotFoundError:
        pass
    return int(conf["LOW"]), int(conf["HIGH"]), int(conf["CV"]), int(conf["NORMAL_LIMIT"])


def decide(capacity, holding, low, high):
    """True = hold (limit input, battery discharges slowly), False = charge normally."""
    if capacity is None or capacity < SAFE:
        return False
    if capacity >= high:
        return True
    if capacity <= low:
        return False
    return holding                      # in between: keep doing what we did (hysteresis)


class Battery:
    """sysfs access; `root` lets tests use a fake /sys."""

    def __init__(self, root=""):
        self.root = root

    def _read(self, path):
        try:
            with open(self.root + path) as f:
                return f.read().strip()
        except OSError:
            return None

    def _write(self, path, value):
        try:
            with open(self.root + path, "w") as f:
                f.write(str(value))
            return True
        except OSError:
            return False

    def capacity(self):
        v = self._read(GAUGE + "/capacity")
        return int(v) if v and v.isdigit() else None

    def readings(self):
        return {k: self._read(f"{GAUGE}/{k}") for k in ("capacity", "voltage_now", "charge_now", "charge_full", "status")}

    def set_limit(self, ua):
        return self._write(CHARGER + "/input_current_limit", ua)

    def set_cv(self, uv):
        return self._write(CHARGER + "/constant_charge_voltage", uv)


class Care:
    def __init__(self, battery, low, high, normal, clock=time.time, state=STATE, log=LOG):
        self.bat, self.low, self.high, self.normal = battery, low, high, normal
        self.clock, self.state_path, self.log_path = clock, state, log
        self.holding = None             # unknown: the first check always writes the limit
        self.last_log = float("-inf")   # first check logs

    def check(self):
        cap = self.bat.capacity()
        hold = decide(cap, bool(self.holding), self.low, self.high)
        if hold != self.holding:
            self.bat.set_limit(HOLD_LIMIT if hold else self.normal)
            print(f"battery {cap} %: {'holding (input limited)' if hold else 'charging normally'}", flush=True)
            self.holding = hold
        now = self.clock()
        r = self.bat.readings()
        self._write(self.state_path, f"{'hold' if hold else 'charge'} {r['capacity']} {r['voltage_now']} {r['status']}\n")
        if now - self.last_log >= LOG_EVERY:
            self.last_log = now
            new = not os.path.exists(self.log_path)
            with open(self.log_path, "a") as f:
                if new:
                    f.write("time,percent,voltage_uv,charge_uah,charge_full_uah,status,mode\n")
                f.write(f"{int(now)},{r['capacity']},{r['voltage_now']},{r['charge_now']},{r['charge_full']},"
                        f"{r['status']},{'hold' if hold else 'charge'}\n")
        return hold

    def stop(self):
        self.bat.set_limit(self.normal)

    @staticmethod
    def _write(path, text):
        try:
            with open(path, "w") as f:
                f.write(text)
        except OSError:
            pass


def main():
    low, high, cv, normal = read_conf()
    bat = Battery()
    bat.set_cv(cv)
    care = Care(bat, low, high, normal)

    def bye(*_):
        care.stop()
        sys.exit(0)

    signal.signal(signal.SIGTERM, bye)
    signal.signal(signal.SIGINT, bye)
    try:
        while True:
            care.check()
            time.sleep(CHECK)
    finally:
        care.stop()


if __name__ == "__main__":
    main()
