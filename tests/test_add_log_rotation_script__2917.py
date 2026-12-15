import gzip, os, re, subprocess, sys, time
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "rotate_dashboard_logs.py"
sys.path.insert(0, str(ROOT / "scripts"))
import rotate_dashboard_logs as r  # noqa: E402


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)


def test_default_max_size_and_retention():
    assert r.DEFAULT_MAX_SIZE == 10 * 1024 * 1024
    assert r.DEFAULT_RETENTION_DAYS == 14


def test_stdlib_only():
    res = subprocess.run([sys.executable, "-I", "-c",
        "import sys,runpy;runpy.run_path(sys.argv[1],run_name='x');"
        "import sys;print(sorted(m for m in sys.modules if m in ('requests','httpx','fastapi','yaml')))",
        str(SCRIPT)], capture_output=True, text=True)
    assert res.stdout.strip() == "[]"


def test_rotation_over_limit_keeps_inode_and_content(tmp_path):
    data = os.urandom(1000) * 11000  # ~11MB
    big = tmp_path / "stdout.log"; big.write_bytes(data)
    small = tmp_path / "small.log"; small.write_bytes(b"x" * 1024)
    ino = big.stat().st_ino
    res = run(tmp_path)
    assert res.returncode == 0
    archives = list(tmp_path.glob("stdout.*.log.gz"))
    assert len(archives) == 1
    assert re.fullmatch(r"stdout\.\d{8}T\d{6}Z\.log\.gz", archives[0].name)
    assert gzip.open(archives[0]).read() == data
    assert big.exists() and big.stat().st_size == 0 and big.stat().st_ino == ino
    assert small.read_bytes() == b"x" * 1024
    assert not list(tmp_path.glob("small.*.gz"))


def test_at_limit_noop(tmp_path):
    f = tmp_path / "a.log"; f.write_bytes(b"x" * 100)
    assert run(tmp_path, "--max-size", 100).returncode == 0
    assert f.stat().st_size == 100 and not list(tmp_path.glob("*.gz"))


def test_custom_max_size(tmp_path):
    f = tmp_path / "a.log"; f.write_bytes(b"x" * 101)
    assert run(tmp_path, "--max-size", 100).returncode == 0
    assert f.stat().st_size == 0 and len(list(tmp_path.glob("a.*.log.gz"))) == 1


def test_prune_old_keep_recent(tmp_path):
    old = tmp_path / "old.log.gz"; old.write_bytes(b"o")
    rec = tmp_path / "recent.log.gz"; rec.write_bytes(b"r")
    now = time.time()
    os.utime(old, (now - 15 * 86400,) * 2)
    os.utime(rec, (now - 1 * 86400,) * 2)
    assert run(tmp_path).returncode == 0
    assert not old.exists() and rec.exists()


def test_retention_configurable(tmp_path):
    f = tmp_path / "x.log.gz"; f.write_bytes(b"o")
    os.utime(f, (time.time() - 3 * 86400,) * 2)
    assert run(tmp_path).returncode == 0 and f.exists()
    assert run(tmp_path, "--retention-days", 2).returncode == 0 and not f.exists()


def test_missing_dir_nonzero(tmp_path):
    res = run(tmp_path / "nope")
    assert res.returncode != 0 and "not found" in res.stderr


def test_runbook_contents():
    docs = list((ROOT / "docs" / "runbooks").glob("*.md"))
    text = "\n".join(p.read_text() for p in docs)
    assert "StartCalendarInterval" in text
    assert "rotate_dashboard_logs.py" in text
    low = text.lower()
    assert "prd" in low and "uat" in low
