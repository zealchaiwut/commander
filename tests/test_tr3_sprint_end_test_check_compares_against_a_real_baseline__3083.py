"""Issue #3083: sprint-end test check compares against a real baseline."""
import types

import pytest

import services.sprint_manager.baseline_recorder as br
import services.sprint_manager.dispatch_runner as dr
import services.sprint_manager.merge_baseline as mb
import services.sprint_manager.pytest_runner as pr

REPO = "zealchaiwut/perf-coach"
BRANCH = "sprint/sprint-9"


def _out(failed, passed):
    lines = "".join(f"FAILED {t} - boom\n" for t in failed)
    return f"{lines}{len(failed)} failed, {passed} passed in 1.0s\n"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMANDER_BASELINE_CHECK", "1")
    (tmp_path / ".commander").mkdir()
    (tmp_path / "wt").mkdir()
    real = dr.subprocess.run
    monkeypatch.setattr(
        dr.subprocess, "run",
        lambda cmd, **kw: types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if cmd and cmd[0] == "git" else real(cmd, **kw))
    calls = []

    def install(results):
        it = iter(results)

        def fake(args, *, cwd, timeout=None, env=None, isolate_db=True, **kw):
            calls.append(list(args))
            rc, out = next(it)
            return types.SimpleNamespace(returncode=rc, stdout=out, stderr="")
        monkeypatch.setattr(pr, "run_pytest", fake)

    def set_baseline(b):
        monkeypatch.setattr(mb, "load_baseline", lambda *a, **k: b)

    def run():
        return dr._gate_sprint_pr(sprint_branch=BRANCH, repo=REPO, cwd=tmp_path / "wt")

    return types.SimpleNamespace(install=install, set_baseline=set_baseline,
                                 run=run, calls=calls, root=tmp_path, mp=monkeypatch)


def _base(ids):
    return mb.Baseline(project=REPO, failed=len(ids), passed=90, skipped=0,
                       failed_test_ids=list(ids), errored_test_ids=[],
                       pytest_args="tests/ -q", recorded_from_ref="develop",
                       recorded_from_sha="abcdef123456")


def test_ac3_known_failures_ignored(env):
    env.set_baseline(_base(["t.py::a", "t.py::b"]))
    env.install([(1, _out(["t.py::a", "t.py::b"], 90))])
    ok, msg = env.run()
    assert ok is True and len(env.calls) == 1


def test_ac3_count_rise_from_flaky_baseline_test_not_a_failure(env):
    env.set_baseline(_base(["t.py::a", "t.py::b"]))
    env.install([(1, _out(["t.py::a", "t.py::b", "t.py::c"], 89)),
                 (0, "1 passed in 0.1s\n")])  # c passes on re-run
    ok, msg = env.run()
    assert ok is True
    assert len(env.calls) == 2 and "t.py::c" in env.calls[1]


def test_ac3_new_failure_that_fails_again_blocks_and_is_named(env):
    env.set_baseline(_base(["t.py::a"]))
    env.install([(1, _out(["t.py::a", "t.py::new"], 89)),
                 (1, "FAILED t.py::new - boom\n1 failed in 0.1s\n")])
    ok, msg = env.run()
    assert ok is False
    assert "t.py::new" in msg
    assert dr._full_suite_failed_tests(msg) == ["t.py::new"]


def test_ac3_rerun_only_targets_new_ids(env):
    env.set_baseline(_base(["t.py::a"]))
    env.install([(1, _out(["t.py::a", "t.py::new"], 89)),
                 (1, "FAILED t.py::new - x\n1 failed in 0.1s\n")])
    env.run()
    assert "t.py::a" not in env.calls[1] and "t.py::new" in env.calls[1]


def test_ac4_no_baseline_records_from_develop_then_passes(env):
    env.set_baseline(None)
    seen = {}

    def rec(**kw):
        seen.update(kw)
        b = _base(["t.py::a"])
        env.set_baseline(b)
        return b, "recorded"
    env.mp.setattr(br, "record_baseline_from_ref", rec)
    env.install([(1, _out(["t.py::a"], 90))])
    ok, msg = env.run()
    assert seen["ref"] == "develop" and seen["repo"] == REPO
    assert ok is True


def test_ac4_recording_failure_refuses_not_crash(env):
    env.set_baseline(None)
    env.mp.setattr(br, "record_baseline_from_ref", lambda **kw: (None, "timed out"))
    ok, msg = env.run()
    assert ok is False and "timed out" in msg


def test_ac2_post_merge_skipped_while_sprint_running(tmp_path):
    recorded = []
    started = br.schedule_post_merge_baseline(
        repo=REPO, project_root=tmp_path, commander_dir=tmp_path,
        running_fn=lambda r, p: True,
        record_fn=lambda **kw: recorded.append(kw) or (None, "x"), background=False)
    assert started is False and recorded == []


def test_ac2_post_merge_records_when_idle(tmp_path, monkeypatch):
    recorded = []
    monkeypatch.setattr(mb, "load_baseline", lambda *a, **k: None)
    started = br.schedule_post_merge_baseline(
        repo=REPO, project_root=tmp_path, commander_dir=tmp_path,
        running_fn=lambda r, p: False,
        record_fn=lambda **kw: recorded.append(kw) or (None, "x"), background=False)
    assert started is True and recorded and recorded[0]["repo"] == REPO


def test_ac2_record_from_ref_never_saves_empty_run(tmp_path, monkeypatch):
    real = br.subprocess.run
    monkeypatch.setattr(
        br.subprocess, "run",
        lambda cmd, **kw: types.SimpleNamespace(returncode=0, stdout="abc", stderr="")
        if cmd and cmd[0] == "git" else real(cmd, **kw))
    monkeypatch.setattr(pr, "run_pytest", lambda *a, **k: types.SimpleNamespace(
        returncode=5, stdout="no tests ran\n", stderr=""))
    saved = []
    monkeypatch.setattr(br, "save_baseline", lambda *a, **k: saved.append(1))
    b, msg = br.record_baseline_from_ref(repo=REPO, cwd=tmp_path, commander_dir=tmp_path)
    assert b is None and not saved


def test_ac2_record_from_ref_saves_ids_from_develop(tmp_path, monkeypatch):
    real = br.subprocess.run
    monkeypatch.setattr(
        br.subprocess, "run",
        lambda cmd, **kw: types.SimpleNamespace(returncode=0, stdout="abc123", stderr="")
        if cmd and cmd[0] == "git" else real(cmd, **kw))
    monkeypatch.setattr(pr, "run_pytest", lambda *a, **k: types.SimpleNamespace(
        returncode=1, stdout=_out(["t.py::a"], 9), stderr=""))
    b, msg = br.record_baseline_from_ref(repo=REPO, cwd=tmp_path, commander_dir=tmp_path)
    assert b.failed_test_ids == ["t.py::a"] and b.recorded_from_ref == "develop"


def test_ac2_merge_endpoint_triggers_rerecord(monkeypatch, tmp_path):
    import apps.dashboard.routers.sprints as sp
    got = []
    monkeypatch.setattr(br, "schedule_post_merge_baseline", lambda **kw: got.append(kw))
    import services.sprint_manager.commander_paths as cp
    monkeypatch.setattr(cp, "discover_commander_dir", lambda p: tmp_path)
    sp._rerecord_baseline_after_merge(REPO, tmp_path)
    assert got and got[0]["repo"] == REPO


def test_ac5_run_dict_carries_test_names():
    run = dr.DispatchRun.__new__(dr.DispatchRun)
    assert "sprint_failure_tests" in dr.dispatch_live_fields(
        {"sprint_failure_tests": ["t.py::x"]})
    assert dr.dispatch_live_fields({"sprint_failure_tests": ["t.py::x"]})["sprint_failure_tests"] == ["t.py::x"]
