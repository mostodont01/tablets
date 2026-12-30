"""Talk to a QEMU test tablet:  qmp.py <socket> shot <file.png> | tap <x 0..1> <y 0..1>"""
import json
import socket
import sys
import time


class Qmp:
    def __init__(self, path):
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(20)
        s.connect(path)
        self.f = s.makefile("rw")
        self.f.readline()
        self.cmd("qmp_capabilities")

    def cmd(self, name, **args):
        self.f.write(json.dumps({"execute": name, "arguments": args}) + "\n")
        self.f.flush()
        while True:
            r = json.loads(self.f.readline())
            if "error" in r:
                raise SystemExit(r["error"])
            if "return" in r:
                return r["return"]

    def tap(self, x, y):
        def mtt(kind, axis="x", value=0, tid=7):
            return {"type": "mtt", "data": {"type": kind, "slot": 0, "tracking-id": tid, "axis": axis, "value": value}}
        self.cmd("input-send-event", events=[mtt("begin"), mtt("data", "x", int(x * 32767)), mtt("data", "y", int(y * 32767)),
                                             {"type": "btn", "data": {"down": True, "button": "touch"}}])
        time.sleep(0.15)
        self.cmd("input-send-event", events=[mtt("end", tid=-1), {"type": "btn", "data": {"down": False, "button": "touch"}}])


if __name__ == "__main__":
    q = Qmp(sys.argv[1])
    if sys.argv[2] == "shot":
        q.cmd("screendump", filename=sys.argv[3], format="png")
    else:
        q.tap(float(sys.argv[3]), float(sys.argv[4]))
