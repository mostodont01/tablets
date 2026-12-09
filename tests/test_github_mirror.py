"""github-mirror: API paging, own repos only, clone vs update."""
import importlib.util
import subprocess
from pathlib import Path

spec = importlib.util.spec_from_file_location("github_mirror", Path(__file__).parents[1] / "tablet/files/github-mirror.py")
gm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gm)


def test_next_link():
    h = ('<https://api.github.com/user/repos?page=2>; rel="next", '
         '<https://api.github.com/user/repos?page=3>; rel="last"')
    assert gm.next_link(h) == "https://api.github.com/user/repos?page=2"
    assert gm.next_link('<https://x?page=1>; rel="prev"') is None
    assert gm.next_link(None) is None


def test_pick_own_only():
    items = [{"name": "a", "clone_url": "https://github.com/me/a.git", "owner": {"login": "Me"}},
             {"name": "b", "clone_url": "https://github.com/org/b.git", "owner": {"login": "org"}}]
    assert gm.pick(items, "me") == [("a", "https://github.com/me/a.git")]


def test_repos_url():
    assert "/users/me/repos" in gm.repos_url("me", "")
    assert "/user/repos" in gm.repos_url("me", "tok")


def test_conf(tmp_path):
    p = tmp_path / "c"
    p.write_text("# x\nUSER=someone\n")
    assert gm.read_conf(str(p)) == "someone"
    assert gm.read_conf(str(tmp_path / "missing")) == ""


def test_mirror_clone_then_update(tmp_path):
    src = tmp_path / "src"
    subprocess.run(["git", "init", "-q", "-b", "main", str(src)], check=True)
    subprocess.run(["git", "-C", str(src), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                    "--allow-empty", "-m", "one"], check=True)
    dest = tmp_path / "mirror"
    dest.mkdir()
    assert gm.mirror("src", str(src), "", dest=str(dest))[0]
    subprocess.run(["git", "-C", str(src), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                    "--allow-empty", "-m", "two"], check=True)
    assert gm.mirror("src", str(src), "", dest=str(dest))[0]
    log = subprocess.run(["git", "-C", str(dest / "src.git"), "log", "--oneline", "main"], capture_output=True, text=True)
    assert len(log.stdout.splitlines()) == 2
