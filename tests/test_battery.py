"""battery-care: 70-80 % hysteresis, safe fallbacks, sysfs writes, health log."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("battery_care", Path(__file__).parents[1] / "tablet/files/battery-care.py")
bc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bc)


def test_decide_hysteresis():
    assert bc.decide(80, False, 70, 80) is True
    assert bc.decide(75, True, 70, 80) is True        # discharging from 80: keep holding
    assert bc.decide(75, False, 70, 80) is False      # charging from 70: keep charging
    assert bc.decide(70, True, 70, 80) is False


def test_decide_safe():
    assert bc.decide(None, True, 70, 80) is False
    assert bc.decide(20, True, 10, 15) is False       # below SAFE always charges, whatever the config


def fake_sys(tmp_path, capacity):
    g = tmp_path / bc.GAUGE.lstrip("/")
    c = tmp_path / bc.CHARGER.lstrip("/")
    g.mkdir(parents=True)
    c.mkdir(parents=True)
    for k, v in {"capacity": capacity, "voltage_now": 4000000, "charge_now": 4000000,
                 "charge_full": 4893616, "status": "Charging"}.items():
        (g / k).write_text(f"{v}\n")
    (c / "input_current_limit").write_text("2000000\n")
    return g, c


def make(tmp_path, capacity):
    g, c = fake_sys(tmp_path, capacity)
    clock = [1000.0]
    care = bc.Care(bc.Battery(str(tmp_path)), 70, 80, 2000000, clock=lambda: clock[0],
                   state=str(tmp_path / "state"), log=str(tmp_path / "log.csv"))
    return care, g, c, clock


def test_cycle(tmp_path):
    care, g, c, clock = make(tmp_path, 85)
    assert care.check() is True
    assert (c / "input_current_limit").read_text() == str(bc.HOLD_LIMIT)
    assert (tmp_path / "state").read_text().startswith("hold 85 ")
    (g / "capacity").write_text("70\n")
    assert care.check() is False
    assert (c / "input_current_limit").read_text() == "2000000"
    (g / "capacity").write_text("78\n")
    assert care.check() is False                      # still charging up to 80
    care.check()
    care.stop()
    assert (c / "input_current_limit").read_text() == "2000000"


def test_health_log_hourly(tmp_path):
    care, g, c, clock = make(tmp_path, 75)
    care.check()
    clock[0] += 60
    care.check()
    clock[0] += bc.LOG_EVERY
    care.check()
    lines = (tmp_path / "log.csv").read_text().splitlines()
    assert lines[0].startswith("time,percent") and len(lines) == 3
    assert lines[1].split(",")[1:3] == ["75", "4000000"]


def test_conf(tmp_path):
    p = tmp_path / "conf"
    p.write_text("LOW=60\nHIGH=75\n# x\n")
    assert bc.read_conf(str(p)) == (60, 75, 4100000, 2000000)
