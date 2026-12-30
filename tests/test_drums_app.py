"""drums-app.sh against local git repositories: missing repo, no installer yet, install, no-op, update, retry."""
import re
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "tablet/files/drums-app.sh"


def git(cwd, *a):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True, capture_output=True)


class Box:
    def __init__(self, tmp):
        self.tmp, self.repo, self.log = tmp, tmp / "repo", tmp / "log"
        (tmp / "conf").write_text(f"REPO={self.repo}\nBRANCH=main\n")
        s = SCRIPT.read_text().replace("/etc/drums.conf", str(tmp / "conf")).replace("/usr/local/src/drum-app", str(tmp / "src"))
        s = s.replace("/var/lib/tablet/drum-app.commit", str(tmp / "done")).replace("/proc/asound", str(tmp / "asound"))
        s = re.sub(r"^systemctl .*$", f"echo restart >> {self.log}", s, flags=re.M)
        (tmp / "app.sh").write_text(s)

    def commit(self, installer):
        if not self.repo.exists():
            self.repo.mkdir()
            git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "tablet").mkdir(exist_ok=True)
        (self.repo / "readme").write_text(str(installer))
        if installer is not None:
            (self.repo / "tablet/install.sh").write_text(installer)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "x")

    def run(self):
        r = subprocess.run(["sh", str(self.tmp / "app.sh")], capture_output=True, text=True)
        return r.returncode, r.stdout

    def lines(self):
        return self.log.read_text().split() if self.log.exists() else []


def test_life_of_an_install(tmp_path):
    b = Box(tmp_path)
    rc, out = b.run()
    assert rc == 0 and "not published" in out                       # no repository yet
    b.commit(None)
    rc, out = b.run()
    assert rc == 0 and "no tablet/install.sh" in out                # repository without an installer
    b.commit(f"echo v1 >> {b.log}")
    assert b.run()[0] == 0 and b.lines() == ["v1", "restart"]
    assert b.run() == (0, "") and b.lines() == ["v1", "restart"]    # up to date
    b.commit(f"echo v2 >> {b.log}")
    st = tmp_path / "asound/card0/pcm0p/sub0"
    st.mkdir(parents=True)
    (st / "status").write_text("state: RUNNING\n")
    assert "playing" in b.run()[1] and len(b.lines()) == 2          # never in the middle of a song
    (st / "status").write_text("closed\n")
    assert b.run()[0] == 0 and b.lines()[2:] == ["v2", "restart"]


def test_failed_install_is_retried(tmp_path):
    b = Box(tmp_path)
    b.commit("exit 3")
    assert b.run()[0] == 3 and b.lines() == []
    assert b.run()[0] == 3                                          # not marked as done
