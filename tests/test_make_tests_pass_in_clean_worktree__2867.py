"""AC coverage for #2867: tests pass in a bare worktree (no built static files)."""
import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TEST_DIRS = [REPO / "tests", REPO / "apps" / "dashboard" / "tests"]
THIS = Path(__file__).resolve()


def _test_files():
    for d in TEST_DIRS:
        for p in d.rglob("test_*.py"):
            if p.resolve() != THIS:
                yield p


def test_ac1_legacy_static_fixture_materialises_and_cleans_up(tmp_path, monkeypatch):
    """AC1: the shared fixture supplies index.html/app.js when absent."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('root_conftest_2867', REPO / 'conftest.py')
    conftest = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conftest)

    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    (src / "index.html").write_text("<html>x</html>")
    (src / "app.js").write_text("var a;")
    (dst / "app.js").write_text("REAL")  # pre-existing file must be preserved
    conftest._LEGACY_STATIC_SRC = src
    conftest._LEGACY_STATIC_DST = dst
    gen = conftest.legacy_static_files.__wrapped__(None) if hasattr(
        conftest.legacy_static_files, "__wrapped__") else None
    if gen is None:
        pytest.skip("fixture wrapper not unwrappable on this pytest version")
    next(gen)
    assert (dst / "index.html").read_text() == "<html>x</html>"
    assert (dst / "app.js").read_text() == "REAL"
    with pytest.raises(StopIteration):
        next(gen)
    assert not (dst / "index.html").exists()
    assert (dst / "app.js").read_text() == "REAL"


def test_ac1_frozen_fixtures_exist_and_nonempty():
    base = REPO / "apps" / "dashboard" / "tests" / "fixtures" / "legacy_static"
    for name in ("index.html", "app.js"):
        assert (base / name).stat().st_size > 1000


def test_ac1_no_test_reads_hardcoded_home_path_files():
    """AC1: no test builds a Path/open() from a /Users/<name>/ literal."""
    bad = []
    for p in _test_files():
        try:
            tree = ast.parse(p.read_text())
        except SyntaxError:
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Call):
                fn = getattr(n.func, "id", getattr(n.func, "attr", ""))
                if fn in ("Path", "open", "PosixPath"):
                    for a in n.args[:1]:
                        if isinstance(a, ast.Constant) and isinstance(a.value, str) \
                                and a.value.startswith("/Users/chaiwutchaianuchittrakul"):
                            bad.append(f"{p.relative_to(REPO)}:{n.lineno}")
    assert not bad, bad


def test_ac1_repaired_path_tests_run_without_filenotfound():
    """AC1: run a repaired file in a subprocess; no FileNotFoundError."""
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_dashboard_polish__6.py",
         "-q", "--tb=short", "-p", "no:cacheprovider"],
        cwd=REPO, capture_output=True, text=True, timeout=300,
    )
    assert "FileNotFoundError" not in r.stdout + r.stderr, r.stdout[-2000:]


def test_ac2_every_skip_has_reason_naming_ticket():
    """AC2: skips added by #2867 carry a reason referencing the ticket."""
    out = subprocess.run(
        ["git", "grep", "-n", "pytest.mark.skip(", "--", "tests", "apps/dashboard/tests"],
        cwd=REPO, capture_output=True, text=True,
    ).stdout.splitlines()
    mine = [l for l in out if "(#2867)" in l]
    assert mine, "expected #2867 skips"
    for l in mine:
        assert re.search(r'reason="[^"]{15,}', l), l


def test_ac2_no_assertion_edits():
    """AC2: diff vs sprint base removes no assert lines in test files."""
    base = subprocess.run(["git", "merge-base", "HEAD", "origin/sprint/sprint-1038"],
                          cwd=REPO, capture_output=True, text=True).stdout.strip()
    if not base:
        pytest.skip("no sprint base available")
    diff = subprocess.run(
        ["git", "diff", base, "HEAD", "-U0", "--", "tests", "apps/dashboard/tests",
         ":!apps/dashboard/tests/fixtures", ":!tests/test_make_tests_pass_in_clean_worktree__2867.py"],
        cwd=REPO, capture_output=True, text=True).stdout
    removed = [l for l in diff.splitlines()
               if l.startswith("-") and not l.startswith("---") and re.match(r"-\s*assert\b", l)]
    assert not removed, removed
