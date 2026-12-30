"""drums-screen: off when unused, on while a song plays, the waking touch is swallowed."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("drums_screen", Path(__file__).parents[1] / "tablet/files/drums-screen.py")
ds = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ds)


class Fake:
    def __init__(self):
        self.t, self.log, self.touches, self.playing = 0.0, [], [], False

    def sound(self):
        return self.playing

    def backlight(self, on):
        self.log.append(("light", on))

    def grab(self, yes):
        self.log.append(("grab", yes))

    def touched(self, wait):
        if self.touches and self.touches[0] <= self.t + wait:
            self.t = max(self.t, self.touches.pop(0))
            return True
        self.t += wait
        return False


def make(timeout=60):
    f = Fake()
    s = ds.Screen(f, timeout, clock=lambda: f.t)
    f.log.clear()
    return f, s


def run(f, s, until):
    while f.t < until:
        s.step()


def test_goes_off_when_unused():
    f, s = make()
    run(f, s, 59)
    assert s.on
    run(f, s, 65)
    assert not s.on and f.log == [("grab", True), ("light", False)]


def test_stays_on_while_a_song_plays():
    f, s = make()
    f.playing = True
    run(f, s, 600)
    assert s.on
    f.playing = False
    run(f, s, 665)
    assert not s.on


def test_waking_touch_is_swallowed_until_released():
    f, s = make()
    run(f, s, 100)
    f.log.clear()
    f.touches = [200.0, 200.2, 200.5]
    run(f, s, 200)
    assert s.on and f.t >= 200.9            # input is given back only after the finger is gone
    assert f.log == [("light", True), ("grab", False)]


def test_zero_means_never_off():
    f, s = make(0)
    run(f, s, 5000)
    assert s.on


def test_sound_and_backlight_files(tmp_path):
    st = tmp_path / "proc/asound/card0/pcm0p/sub0"
    st.mkdir(parents=True)
    bl = tmp_path / "sys/class/backlight/x"
    bl.mkdir(parents=True)
    (bl / "bl_power").write_text("0")
    hw = ds.Tablet(str(tmp_path))
    (st / "status").write_text("closed\n")
    assert not hw.sound()
    (st / "status").write_text("state: RUNNING\n")
    assert hw.sound()
    hw.backlight(False)
    assert (bl / "bl_power").read_text() == "4"


def test_timeout_from_conf(tmp_path):
    c = tmp_path / "drums.conf"
    c.write_text("REPO=x\nSCREEN_OFF=120   # two minutes\n")
    assert ds.read_timeout(str(c)) == 120
    assert ds.read_timeout(str(tmp_path / "missing")) == 900
    assert ds.read_timeout(str(Path(__file__).parents[1] / "tablet/files/drums.conf")) == 900
