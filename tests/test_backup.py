"""tablet-backup: config, once-a-day decision, restic arguments."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("tablet_backup", Path(__file__).parents[1] / "tablet/files/tablet-backup.py")
tb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tb)


def test_conf(tmp_path):
    c = tmp_path / "conf"
    c.write_text("# comment\nREPO=sftp:desktop:/F:/Backups/server\nPATHS=/home/otos\n"
                 "EXCLUDE=/home/otos/.cache /home/otos/**/.venv\n")
    assert tb.read_conf(str(c)) == ("sftp:desktop:/F:/Backups/server", ["/home/otos"],
                                    ["/home/otos/.cache", "/home/otos/**/.venv"])


def test_conf_missing_means_no_repo(tmp_path):
    repo, paths, exclude = tb.read_conf(str(tmp_path / "missing"))
    assert repo == "" and exclude == []


def test_state(tmp_path):
    s = tmp_path / "last"
    assert tb.read_state(str(s)) == (0.0, 0.0)
    s.write_text("100.5 50\n")
    assert tb.read_state(str(s)) == (100.5, 50.0)
    s.write_text("garbage")
    assert tb.read_state(str(s)) == (0.0, 0.0)


def test_due():
    assert tb.due(tb.EVERY, 0)
    assert not tb.due(tb.EVERY - 1, 0)
    assert tb.due(10, 5, force=True)


def test_backup_args():
    args = tb.backup_args(["/home/otos"], ["/home/otos/.cache"])
    assert args[0] == "backup" and "--exclude-caches" in args
    assert args[args.index("--exclude") + 1] == "/home/otos/.cache"
    assert args[-1] == "/home/otos"


def test_no_repo_does_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(tb, "CONF", str(tmp_path / "missing"))
    monkeypatch.setattr(tb, "restic", lambda *a, **k: (_ for _ in ()).throw(AssertionError("restic called")))
    assert tb.main([]) == 0


def test_desktop_off_skips(monkeypatch, tmp_path):
    c = tmp_path / "conf"
    c.write_text("REPO=sftp:desktop:/F:/Backups/x\n")
    monkeypatch.setattr(tb, "CONF", str(c))
    monkeypatch.setattr(tb, "STATE", str(tmp_path / "state"))
    monkeypatch.setattr(tb, "reachable", lambda: False)
    monkeypatch.setattr(tb, "restic", lambda *a, **k: (_ for _ in ()).throw(AssertionError("restic called")))
    assert tb.main([]) == 0
    assert not (tmp_path / "state").exists()
