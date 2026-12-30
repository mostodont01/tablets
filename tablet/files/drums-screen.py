#!/usr/bin/env python3
"""drums-screen: turn the backlight off after SCREEN_OFF seconds (/etc/drums.conf) without touch, keys or sound.

It stays on while a song plays. The touch or key that wakes it is swallowed (the devices are grabbed while the
screen is off), so it can't press something in the app by accident. Runs as root (drums-screen.service).
"""
import fcntl
import glob
import os
import select
import signal
import sys
import time

EVIOCGRAB = 0x40044590
CONF = "/etc/drums.conf"
RELEASED = 0.4          # seconds without events after the waking touch before the app gets input again


def read_timeout(path=CONF):
    try:
        for line in open(path):
            if line.startswith("SCREEN_OFF="):
                return int(line.split("=", 1)[1].split("#")[0].strip())
    except (OSError, ValueError):
        pass
    return 900


class Tablet:
    """The real hardware. Tests use a fake with the same methods."""

    def __init__(self, root=""):
        self.root = root
        self.fds = {}

    def sound(self):
        for f in glob.glob(self.root + "/proc/asound/card*/pcm*p/sub*/status"):
            try:
                if "RUNNING" in open(f).read():
                    return True
            except OSError:
                pass
        return False

    def backlight(self, on):
        for f in glob.glob(self.root + "/sys/class/backlight/*/bl_power"):
            with open(f, "w") as fh:
                fh.write("0" if on else "4")

    def grab(self, yes):
        for fd in self.fds.values():
            try:
                fcntl.ioctl(fd, EVIOCGRAB, 1 if yes else 0)
            except OSError:
                pass

    def scan(self):
        for path in set(glob.glob("/dev/input/event*")) - self.fds.keys():     # e.g. the keyboard was attached
            try:
                self.fds[path] = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                pass

    def touched(self, wait):
        """Wait up to `wait` seconds; True when any input device sent something."""
        hit = False
        for fd in select.select(list(self.fds.values()), [], [], wait)[0]:
            try:
                hit = bool(os.read(fd, 4096)) or hit
            except BlockingIOError:
                pass
            except OSError:         # unplugged
                path = next(p for p, f in self.fds.items() if f == fd)
                os.close(self.fds.pop(path))
        return hit


class Screen:
    def __init__(self, hw, timeout, clock=time.monotonic):
        self.hw, self.timeout, self.clock = hw, timeout, clock
        self.on, self.last = True, clock()
        hw.backlight(True)

    def step(self):
        used = self.hw.touched(1.0 if self.on else 5.0)
        if used or self.hw.sound():
            self.last = self.clock()
            if not self.on:
                self.wake()
        elif self.on and self.timeout and self.clock() - self.last >= self.timeout:
            self.on = False
            self.hw.grab(True)
            self.hw.backlight(False)

    def wake(self):
        self.on = True
        self.hw.backlight(True)
        while self.hw.touched(RELEASED):        # until the finger is off the screen
            pass
        self.hw.grab(False)


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    hw = Tablet()
    screen = Screen(hw, read_timeout())
    scanned = 0.0
    try:
        while True:
            if screen.on and time.monotonic() - scanned > 10:
                hw.scan()
                scanned = time.monotonic()
            screen.step()
            if not hw.fds:
                time.sleep(1)
    finally:
        hw.backlight(True)


if __name__ == "__main__":
    main()
