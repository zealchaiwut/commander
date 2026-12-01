"""AC tests for issue #2405: flake retry, staleness, clean-tree recording.

No live HTTP; github comments stubbed, git run against tmp repos.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))

from services.sprint_manager import merge_baseline as mb  # noqa: E402


def _load(name):
    spec = importlib.util.spec_from_file_location(
        f"{name}_2405", REPO_ROOT / "scripts" / f"{name}.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ff = _load("finish_feature")
rec = _load("record_test_baseline")

BASE = mb.Baseline(
    project="o/r", failed=1, passed=10,
    failed_test_ids=["tests/t.py::old"], recorded_from_ref="x",
)
RUN1 = (
    "FAILED tests/t.py::old - E\nFAILED tests/t.py::flaky - E\n"
    "2 failed, 9 passed in 1s\n"
)


@pytest.fixture
def gate(monkeypatch, tmp_path):
    comments = []
    monkeypatch.setattr(ff, "_post_comment", lambda n, b, r: comments.append(b))
    monkeypatch.setattr(ff, "_changed_files_vs_target", lambda b, t: ["a.py"])
    monkeypatch.setattr(mb, "load_baseline", lambda p, d: BASE)
    monkeypatch.setattr(
        mb, "baseline_staleness", lambda b, t, **k: mb.Staleness(False)
    )
    return comments


def _suite(monkeypatch, rerun_out):
    calls = []

    def fake(branch, timeout, args=None, explicit_args=None):
        calls.append(explicit_args)
        return (rerun_out if explicit_args else RUN1, False)

    monkeypatch.setattr(ff, "_run_suite_on_branch", fake)
    return calls


# --- AC1: retry ------------------------------------------------------------

def test_flaky_failure_passing_on_retry_does_not_refuse(monkeypatch, gate):
    calls = _suite(monkeypatch, "1 passed in 0.1s\n")
    ff._baseline_check_or_exit(1, "feature/1-x", "develop", "o/r", False)
    assert calls[1][-1] == "tests/t.py::flaky"
    assert len(calls) == 2 and gate == []


def test_failure_that_fails_again_still_refuses(monkeypatch, gate):
    _suite(monkeypatch, "FAILED tests/t.py::flaky - E\n1 failed in 0.1s\n")
    with pytest.raises(SystemExit):
        ff._baseline_check_or_exit(1, "feature/1-x", "develop", "o/r", False)
    assert gate and "tests/t.py::flaky" in gate[0]


def test_unreadable_rerun_forgives_nothing():
    assert mb.flaky_ids_after_rerun(["a::b"], "could not create worktree") == []
    assert mb.flaky_ids_after_rerun(["a::b", "c::d"], "FAILED c::d - x\n1 failed, 1 passed") == ["a::b"]


# --- AC2: staleness --------------------------------------------------------

def _repo(tmp_path):
    def g(*a):
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)
    g("init", "-q", "-b", "develop")
    g("config", "user.email", "t@t")
    g("config", "user.name", "t")
    shas = []
    for i in range(4):
        (tmp_path / "f").write_text(str(i))
        g("add", "f")
        g("commit", "-qm", f"c{i}")
        shas.append(subprocess.run(["git", "rev-parse", "HEAD"], cwd=tmp_path,
                                   capture_output=True, text=True).stdout.strip())
    return g, shas


def _runner(tmp_path):
    def run(args):
        r = subprocess.run(["git", *args], cwd=tmp_path, capture_output=True, text=True)
        return r.returncode == 0, r.stdout.strip()
    return run


def test_old_baseline_is_stale(tmp_path):
    _, shas = _repo(tmp_path)
    b = mb.Baseline(project="p", failed=0, passed=1, recorded_from_sha=shas[0])
    s = mb.baseline_staleness(b, "develop", max_commits=2, run=_runner(tmp_path))
    assert s.stale and s.commits_behind == 3 and "3 commits" in s.message
    s = mb.baseline_staleness(b, "develop", max_commits=5, run=_runner(tmp_path))
    assert not s.stale


def test_non_ancestor_baseline_is_stale(tmp_path):
    g, shas = _repo(tmp_path)
    g("checkout", "-q", "-b", "other", shas[0])
    (tmp_path / "g").write_text("x")
    g("add", "g")
    g("commit", "-qm", "o")
    other = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tmp_path,
                           capture_output=True, text=True).stdout.strip()
    b = mb.Baseline(project="p", failed=0, passed=1, recorded_from_sha=other)
    s = mb.baseline_staleness(b, "develop", run=_runner(tmp_path))
    assert s.stale and "not an ancestor" in s.message


def test_stale_warns_by_default_and_refuses_when_configured(monkeypatch, gate, capsys):
    monkeypatch.setattr(
        mb, "baseline_staleness", lambda b, t, **k: mb.Staleness(True, "too old", 99)
    )
    _suite(monkeypatch, "1 passed\n")
    monkeypatch.setattr(ff, "_run_suite_on_branch", lambda *a, **k: ("1 failed, 9 passed\nFAILED tests/t.py::old - E\n", False))
    monkeypatch.delenv("COMMANDER_BASELINE_STALE_MODE", raising=False)
    ff._baseline_check_or_exit(1, "feature/1-x", "develop", "o/r", False)
    assert "stale baseline" in capsys.readouterr().err
    monkeypatch.setenv("COMMANDER_BASELINE_STALE_MODE", "refuse")
    with pytest.raises(SystemExit):
        ff._baseline_check_or_exit(1, "feature/1-x", "develop", "o/r", False)


# --- AC3: clean tree -------------------------------------------------------

def test_dirty_tree_detected_and_clean_not(tmp_path):
    _repo(tmp_path)
    assert rec.dirty_paths(tmp_path) == []
    (tmp_path / "junk").write_text("x")
    assert rec.dirty_paths(tmp_path) == ["?? junk"]


def test_record_refuses_dirty_tree(tmp_path, monkeypatch, capsys):
    _repo(tmp_path)
    (tmp_path / "junk").write_text("x")
    monkeypatch.setattr(sys, "argv", ["r", "--repo", "o/r", "--repo-root", str(tmp_path)])
    monkeypatch.setattr(rec, "_record", lambda *a, **k: pytest.fail("must not measure"))
    with pytest.raises(SystemExit) as e:
        rec.main()
    assert e.value.code == 1 and "uncommitted" in capsys.readouterr().err


def test_worktree_mode_records_from_throwaway_worktree(tmp_path, monkeypatch):
    _repo(tmp_path)
    (tmp_path / "junk").write_text("x")  # dirty clone is irrelevant in --worktree
    seen = {}

    def fake_record(args, root, label_ref=None):
        seen["root"], seen["clean"] = root, rec.dirty_paths(root)
        seen["exists"] = root.exists()

    monkeypatch.setattr(rec, "_record", fake_record)
    monkeypatch.setattr(sys, "argv", ["r", "--repo", "o/r", "--repo-root", str(tmp_path), "--worktree"])
    rec.main()
    assert seen["exists"] and seen["clean"] == []
    assert not seen["root"].exists()  # removed afterwards


# --- AC4: regenerate after sprint merge ------------------------------------

def test_regenerate_launches_detached_record_and_respects_opt_out(monkeypatch, tmp_path):
    got = {}
    ok = mb.regenerate_baseline_after_sprint_merge(
        "o/r", tmp_path, popen=lambda cmd, **kw: got.update(cmd=cmd, kw=kw)
    )
    assert ok and "--worktree" in got["cmd"] and got["kw"]["start_new_session"]
    monkeypatch.setenv("COMMANDER_BASELINE_AUTO_RECORD", "0")
    assert not mb.regenerate_baseline_after_sprint_merge("o/r", tmp_path, popen=lambda *a, **k: pytest.fail())
