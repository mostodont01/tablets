"""tablet-status: parsers and the rendered page."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("tablet_status", Path(__file__).parents[1] / "tablet/files/tablet-status.py")
ts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ts)


def test_ago_duration():
    assert ts.ago(None) == "never" and ts.ago(30) == "30 s ago" and ts.ago(600) == "10 min ago"
    assert ts.ago(5 * 3600) == "5 h ago" and ts.ago(3 * 86400) == "3 days ago"
    assert ts.duration(3 * 86400 + 3600 + 120) == "3d 1h 2m" and ts.duration(125) == "0h 2m"


def test_parsers():
    wl = ("Inter-| sta-|   Quality        |   Discarded packets\n face | tus | link level noise |  nwid  crypt\n"
          " wlan0: 0000   49.  -61.  -256        0      0\n")
    assert ts.wifi_signal(wl) == 70
    assert ts.wifi_signal("") is None
    assert ts.ipv4("2: wlan0: <UP>\n    inet 192.168.1.143/24 brd 192.168.1.255 scope global wlan0\n") == "192.168.1.143"
    assert ts.ipv4("") is None
    t = ts.tailscale('{"BackendState": "Running", "Self": {"TailscaleIPs": ["100.1.2.3"]},'
                     ' "Peer": {"a": {"Online": true}, "b": {"Online": false}}}')
    assert t == {"state": "Running", "ip": "100.1.2.3", "peers": 1}
    assert ts.tailscale("")["state"] == "?"
    assert ts.watchdog("down 1000.5") == ("down", 1000.5) and ts.watchdog(None) == (None, None)
    assert ts.battery("hold 79 4100000 Discharging")["volts"] == 4.1
    assert ts.battery("x") is None


def info(**over):
    i = {"now": 100000.0, "host": "server", "uptime": 3700, "load": "0.05", "mem": 20.0, "disk": (14.0, 22.0),
         "temp": 41.0, "reboot": False, "ssid": "home", "signal": 70, "ip": "192.168.1.143",
         "net": ("up", 99000.0), "ts": {"state": "Running", "ip": "100.1.2.3", "peers": 3},
         "bat": {"mode": "hold", "percent": 78, "volts": 4.05, "status": "Discharging"},
         "services": [("tailscaled", "active"), ("plum-hub", "failed")],
         "backup": 3600.0, "copy": None, "mirror": (27, 7200.0)}
    i.update(over)
    return i


def levels(lines, word):
    return [lvl for text, lvl in lines if word in text]


def test_render_healthy_parts():
    page = ts.render(info())
    text = "\n".join(t for t, _ in page)
    assert "server" in text and "internet   ok" in text and "78 %" in text and "27 repos" in text
    assert levels(page, "plum-hub") == ["bad"] and levels(page, "tailscaled") == ["ok"]
    assert levels(page, "laptop copy") == ["warn"]          # never ran yet
    assert "reboot" not in text


def test_render_problems():
    page = ts.render(info(net=("down", 99000.0), ssid=None, ip=None, bat=None, reboot=True, disk=(95.0, 1.0)))
    text = "\n".join(t for t, _ in page)
    assert "DOWN for 0h 16m" in text and "not connected" in text and "battery-care not running" in text
    assert "need a reboot" in text
    assert levels(page, "internet") == ["bad"] and levels(page, "disk") == ["bad"]
