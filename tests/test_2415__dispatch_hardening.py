"""Dispatch hardening follow-ups (#2415). tmp state + mocks only."""
from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services.sprint_manager import dispatch_runner as dr  # noqa: E402
from services.sprint_manager.complete_after_dispatch import (  # noqa: E402
    complete_after_dispatch,
    summarize_pr_state,
)


def _save(tmp_path, rid="r1", status="running", tickets=(1,)):
    run = dr.DispatchRun(run_id=rid, sprint_label="sprint-1", tickets=list(tickets), status=status)
    dr.save_run(run, tmp_path)
    return run


def _fake_claude(tmp_path, body):
    p = tmp_path / "fakeclaude"
    p.write_text("#!/bin/sh\n" + body + "\n")
    p.chmod(0o755)
    return p


def test_stop_kills_running_agent_process_group_promptly(tmp_path, monkeypatch):
    run = _save(tmp_path)
    monkeypatch.setenv("COMMANDER_CLAUDE_BIN", str(_fake_claude(tmp_path, "sleep 60")))
    results: list = []

    def go():
        dr._CURRENT.run_id = run.run_id
        dr._CURRENT.repo_root = tmp_path
        results.append(dr.default_spawn(
            "coder", 1, "o/r", cwd=tmp_path, baseline_note="x", prompt="p", timeout=60,
        ))

    t = threading.Thread(target=go)
    t.start()
    for _ in range(100):
        if "r1" in dr._ACTIVE_PROCS:
            break
        time.sleep(0.05)
    assert "r1" in dr._ACTIVE_PROCS
    t0 = time.time()
    assert dr.request_stop("r1", tmp_path) is True
    t.join(timeout=15)
    assert not t.is_alive()
    assert time.time() - t0 < 10
    ok, detail = results[0]
    assert ok is False and "stopped" in detail
    assert not dr.pid_path("r1", tmp_path).exists()


def test_stop_mid_step_marks_run_stopped_and_cleans_flag(tmp_path):
    _save(tmp_path, status="queued")

    def spawn(step, issue, repo, **kw):
        dr.request_stop("r1", tmp_path)
        return False, "killed"

    run = dr.DispatchRun(run_id="r1", sprint_label="sprint-1", tickets=[1])
    out = dr.execute_run(run, repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None)
    assert out.status == "stopped"
    assert not dr.stop_flag_path("r1", tmp_path).exists()


def test_bad_cwd_reported_distinctly_from_missing_cli(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMANDER_CLAUDE_BIN", str(tmp_path / "nope"))
    ok, msg = dr.default_spawn("coder", 1, "o/r", cwd=tmp_path / "missing", baseline_note="x", prompt="p")
    assert not ok and "working directory does not exist" in msg
    ok, msg = dr.default_spawn("coder", 1, "o/r", cwd=tmp_path, baseline_note="x", prompt="p")
    assert not ok and "CLI not found" in msg


def test_sweep_terminates_orphan_agent_and_records_pid(tmp_path, monkeypatch):
    _save(tmp_path)
    dr.pid_path("r1", tmp_path).write_text("424242")
    killed = []
    monkeypatch.setattr(dr, "_is_agent_process", lambda pid: True)
    monkeypatch.setattr(dr, "_kill_group", lambda pid, sig=15: killed.append(pid) or True)
    assert dr.mark_stale_runs_interrupted(tmp_path) == 1
    data = json.loads(dr.run_path("r1", tmp_path).read_text())
    assert killed == [424242]
    assert data["orphan_agent_pid"] == 424242 and data["orphan_agent_action"] == "terminated"
    assert not dr.pid_path("r1", tmp_path).exists()


def test_sweep_never_kills_unrelated_pid(tmp_path, monkeypatch):
    _save(tmp_path)
    dr.pid_path("r1", tmp_path).write_text("424242")
    killed = []
    monkeypatch.setattr(dr, "_is_agent_process", lambda pid: False)
    monkeypatch.setattr(dr, "_kill_group", lambda pid, sig=15: killed.append(pid))
    dr.mark_stale_runs_interrupted(tmp_path)
    assert killed == []
    assert json.loads(dr.run_path("r1", tmp_path).read_text())["orphan_agent_action"] == "not_running"


def test_sweep_removes_stale_stop_files(tmp_path):
    _save(tmp_path, rid="d", status="done")
    dr.stop_flag_path("d", tmp_path).write_text("x")
    dr.stop_flag_path("ghost", tmp_path).write_text("x")
    dr.mark_stale_runs_interrupted(tmp_path)
    assert not dr.stop_flag_path("d", tmp_path).exists()
    assert not dr.stop_flag_path("ghost", tmp_path).exists()


def _done_run(tmp_path):
    run = dr.DispatchRun(run_id="r1", sprint_label="sprint-1", tickets=[1], status="done",
                         repo="o/r", sprint_pr_number=9, finished_at="2026-01-01")
    dr.save_run(run, tmp_path)


def _complete(tmp_path, state, merges):
    def merge(url, repo):
        merges.append(url)
        return True, "merged"

    return complete_after_dispatch(
        project_root=tmp_path, sprint_label="sprint-1", repo="o/r",
        merge_pr_fn=merge, pr_state_fn=lambda u, r: state,
    )


def test_complete_is_noop_success_when_already_merged(tmp_path):
    _done_run(tmp_path)
    merges: list = []
    res = _complete(tmp_path, {"state": "MERGED", "ci": "passing"}, merges)
    assert res["ok"] and res["merged"] and res["already_merged"]
    assert merges == []


@pytest.mark.parametrize("state,frag", [
    ({"state": "CLOSED", "ci": "passing"}, "not open"),
    ({"state": "OPEN", "ci": "failing"}, "CI is failing"),
    ({"state": "OPEN", "ci": "pending"}, "CI is pending"),
])
def test_complete_refuses_closed_or_red_pr(tmp_path, state, frag):
    _done_run(tmp_path)
    merges: list = []
    res = _complete(tmp_path, state, merges)
    assert not res["ok"] and frag in res["errors"][0]
    assert merges == []


def test_complete_merges_open_green_pr(tmp_path):
    _done_run(tmp_path)
    merges: list = []
    res = _complete(tmp_path, {"state": "OPEN", "ci": "passing"}, merges)
    assert res["ok"] and res["merged"] and len(merges) == 1


def test_summarize_pr_state_rollup():
    assert summarize_pr_state({"state": "open", "statusCheckRollup": []}) == {"state": "OPEN", "ci": "none"}
    ok = [{"status": "COMPLETED", "conclusion": "SUCCESS"}]
    assert summarize_pr_state({"state": "OPEN", "statusCheckRollup": ok})["ci"] == "passing"
    bad = ok + [{"status": "COMPLETED", "conclusion": "FAILURE"}]
    assert summarize_pr_state({"state": "OPEN", "statusCheckRollup": bad})["ci"] == "failing"
    pend = ok + [{"status": "IN_PROGRESS", "conclusion": ""}]
    assert summarize_pr_state({"state": "OPEN", "statusCheckRollup": pend})["ci"] == "pending"


def test_missing_baseline_refuses_before_suite_runs(monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import finish_feature as ff
    from services.sprint_manager import merge_baseline as mb

    monkeypatch.delenv("COMMANDER_BASELINE_CHECK", raising=False)
    monkeypatch.setattr(mb, "load_baseline", lambda *a, **k: None)
    monkeypatch.setattr(ff, "_changed_files_vs_target", lambda *a: ["services/x.py"])
    suite_calls = []
    monkeypatch.setattr(ff, "_run_suite_on_branch", lambda *a, **k: suite_calls.append(a) or ("", False))
    comments = []
    monkeypatch.setattr(ff, "_post_comment", lambda *a: comments.append(a))
    with pytest.raises(SystemExit) as ei:
        ff._baseline_check_or_exit(1, "feature/1-x", "develop", "o/r", False)
    assert ei.value.code == 1
    assert suite_calls == []
    assert comments and "no baseline" in comments[0][1]
