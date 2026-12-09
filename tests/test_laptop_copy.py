"""laptop-copy: path lists, free-space parsing, once-a-day decision."""
import importlib.machinery
import importlib.util
from pathlib import Path

path = str(Path(__file__).parents[1] / "scripts/laptop-copy")
loader = importlib.machinery.SourceFileLoader("laptop_copy", path)
spec = importlib.util.spec_from_loader("laptop_copy", loader)
lc = importlib.util.module_from_spec(spec)
loader.exec_module(lc)


def test_paths(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    (tmp_path / "include-local").write_text(f"{a}\n# comment\n{tmp_path}/missing\n")
    (tmp_path / "include-tablet").write_text(f"{b}\n{a}\n\n")
    assert lc.paths("include-local", "include-tablet", "nope", cfg=str(tmp_path)) == [str(a), str(b)]


def test_free_gb():
    df = "Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/mmcblk0p2 28000000 3600000 23068672 14% /\n"
    assert lc.free_gb(df) == 22.0
    assert lc.free_gb("") is None


def test_due():
    assert lc.due(lc.EVERY, 0) and not lc.due(lc.EVERY - 1, 0)
