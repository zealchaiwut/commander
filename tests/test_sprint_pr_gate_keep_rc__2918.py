"""Issue #2918: sprint-PR gate keeps rc/output, logs, retries once on empty run."""
import types

import pytest

import services.sprint_manager.dispatch_runner as dr
import services.sprint_manager.merge_baseline as mb
import services.sprint_manager.pytest_runner as pr

REPO = "zealchaiwut/commander"
BRANCH = "sprint/sprint-1043"
GOOD = "10 failed, 90 passed, 1 skipped in 5.00s\n"


@pytest.fixture
def gate(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMANDER_BASELINE_CHECK", "1")
    (tmp_path / ".commander").mkdir()
    (tmp_path / "wt").mkdir()
    real = dr.subprocess.run
    monkeypatch.setattr(
        dr.subprocess, "run",
        lambda cmd, **kw: types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if cmd and cmd[0] == "git" else real(cmd, **kw),
    )
    base = mb.Baseline(project=REPO, failed=10, passed=90, skipped=1,
                       failed_test_ids=[], pytest_args="tests/ -q")
    monkeypatch.setattr(mb, "load_baseline", lambda *a, **k: base)
    calls = []

    def install(results):
        it = iter(results)

        def fake(args, *, cwd, timeout=None, env=None, isolate_db=True, **kw):
            calls.append(cwd)
            rc, out = next(it)
            return types.SimpleNamespace(returncode=rc, stdout=out, stderr="")
        monkeypatch.setattr(pr, "run_pytest", fake)

    def run(**kw):
        return dr._gate_sprint_pr(sprint_branch=BRANCH, repo=REPO, cwd=tmp_path / "wt", **kw)

    return types.SimpleNamespace(install=install, run=run, calls=calls, root=tmp_path)


def test_rc_minus9_no_summary_retries_once_and_refuses(gate):
    out = "garbage line\n" * 3 + "Killed: 9 TAILMARKER"
    gate.install([(-9, out), (-9, out)])
    ok, msg = gate.run(run_id="r1")
    assert ok is False
    assert len(gate.calls) == 2
    assert "rc=-9" in msg
    assert "TAILMARKER" in msg
    log = gate.root / ".commander/logs/dispatch/r1/sprint-pr-gate.log"
    assert str(log) in msg
    assert log.exists() and "TAILMARKER" in log.read_text()


def test_empty_then_normal_uses_retry_counts(gate):
    gate.install([(-9, "nothing"), (1, GOOD)])
    ok, msg = gate.run(run_id="r2")
    assert len(gate.calls) == 2
    assert ok is True
    assert "90" in msg or "10" in msg


def test_real_summary_no_retry_and_log_written(gate):
    gate.install([(1, GOOD)])
    ok, msg = gate.run(run_id="r3")
    assert len(gate.calls) == 1
    assert ok is True
    log = gate.root / ".commander/logs/dispatch/r3/sprint-pr-gate.log"
    assert "90 passed" in log.read_text()


def test_negative_rc_with_partial_summary_not_success(gate):
    gate.install([(-11, GOOD)])
    ok, msg = gate.run(run_id="r4")
    assert ok is False
    assert "rc=-11" in msg
    assert len(gate.calls) == 1


def test_no_run_id_falls_back_to_timestamped_log(gate):
    gate.install([(1, GOOD)])
    ok, msg = gate.run()
    logs = list((gate.root / ".commander/logs").glob("sprint-pr-gate-sprint-sprint-1043-*.log"))
    assert len(logs) == 1
