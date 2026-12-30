"""wifi-watchdog: escalates rejoin -> driver reload -> reboot while the Wi-Fi is down."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("wifi_watchdog", Path(__file__).parents[1] / "tablet/files/wifi-watchdog.py")
wd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wd)


class FakeSystem:
    def __init__(self, up=7200.0):
        self.is_online, self.up, self.calls = True, up, []

    def online(self):
        return self.is_online

    def uptime(self):
        return self.up

    def powersave_off(self):
        self.calls.append("powersave_off")

    def rejoin(self):
        self.calls.append("rejoin")

    def reload(self):
        self.calls.append("reload")

    def reboot(self):
        self.calls.append("reboot")


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


def run_for(dog, clock, seconds, step=30):
    """Check every `step` s for `seconds`; returns the actions with their time."""
    out = []
    end = clock.t + seconds
    while clock.t <= end:
        a = dog.check()
        if a:
            out.append((clock.t, a))
        clock.t += step
    return out


def make(up=7200.0, state="/nonexistent/state"):
    s, c = FakeSystem(up), Clock()
    return wd.Watchdog(s, clock=c, wall=lambda: 1000 + c.t, state=state), s, c


def test_online_does_nothing():
    dog, s, c = make()
    assert run_for(dog, c, 3600) == []
    assert s.calls == []


def test_escalation_order():
    dog, s, c = make()
    s.is_online = False
    acts = run_for(dog, c, 1900)
    assert acts[0] == (90, "rejoin")
    assert (270, "rejoin") in acts                      # repeats every 3 min
    assert (360, "reload") in acts
    assert (960, "reload") in acts                      # every 10 min
    assert acts[-1] == (1800, "reboot")
    # a reload resets the rejoin timer: no rejoin right after a reload
    assert (390, "rejoin") not in acts and (450, "rejoin") not in acts
    assert s.calls.count("powersave_off") == len(acts)


def test_no_reboot_soon_after_boot():
    dog, s, c = make(up=600)
    s.is_online = False
    acts = run_for(dog, c, 2400)
    assert "reboot" not in [a for _, a in acts]
    assert "reload" in [a for _, a in acts]


def test_recovery_resets():
    dog, s, c = make()
    s.is_online = False
    run_for(dog, c, 100)                                # one rejoin at 90 s
    s.is_online = True
    dog.check()
    assert dog.down_since is None and s.calls[-1] == "powersave_off"
    s.is_online = False
    t0 = c.t
    acts = run_for(dog, c, 100)
    assert acts[0] == (t0 + 90, "rejoin")               # starts again from the first step


def test_gateway_parse():
    assert wd.gateway("default via 192.168.1.1 dev wlan0 proto dhcp src 192.168.1.143 metric 3003\n") == "192.168.1.1"
    assert wd.gateway("") is None
    assert wd.gateway("192.168.1.0/24 dev wlan0 scope link\n") is None


def test_state_file(tmp_path):
    st = tmp_path / "state"
    dog, s, c = make(state=str(st))
    dog.check()
    assert st.read_text() == "up 1000.0\n"
    c.t = 50.0
    s.is_online = False
    dog.check()
    c.t = 80.0
    dog.check()
    assert st.read_text() == "down 1050.0\n"           # since when, not rewritten every check


def test_reboot_can_be_turned_off(monkeypatch):
    monkeypatch.setattr(wd, "REBOOT", False)                        # drums role: WIFI_WATCHDOG_REBOOT=0
    dog, s, c = make()
    s.is_online = False
    acts = [a for _, a in run_for(dog, c, 4000)]
    assert "reboot" not in acts and "reload" in acts and "rejoin" in acts
