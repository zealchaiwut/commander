"""AC tests for #2695 — real agent time/tokens in dispatch telemetry.

No live HTTP, no real agents: spawn is a fake, the hook's urlopen is captured
and replayed into a TestClient (no lifespan).
"""
from __future__ import annotations

import io
import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(REPO_ROOT), str(REPO_ROOT / "apps" / "dashboard"), str(REPO_ROOT / "hooks")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from services.sprint_manager import dispatch_runner as dr  # noqa: E402


@pytest.fixture(autouse=True)
def _reviewer_soft_fail(monkeypatch):
    """#2959: a reviewer without a 'Reviewer complete:' line fails the step.

    These fakes predate that contract and are not about reviewer findings, so
    run them with the documented soft-fail switch.
    """
    monkeypatch.setenv("COMMANDER_REVIEW_SOFT_FAIL", "1")


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db_path = tmp_path / "t2695.db"
    monkeypatch.setenv("DB_PATH", str(db_path))
    import db
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    return db


def _client():
    from fastapi import FastAPI
    from routers import sprint_history, logs
    app = FastAPI()
    app.include_router(sprint_history.router)
    app.include_router(logs.router)
    from fastapi.testclient import TestClient
    return TestClient(app)  # no `with` => no lifespan


def _run_hook(monkeypatch, client, tmp_path):
    """Run the real post_tool_used hook; replay its POST into the TestClient."""
    import post_tool_used as hook
    tp = tmp_path / "t.jsonl"
    tp.write_text(json.dumps({"type": "assistant", "message": {"usage": {
        "input_tokens": 10, "output_tokens": 5,
        "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}}}) + "\n")
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(
        {"session_id": "s1", "transcript_path": str(tp), "cwd": "/x"})))
    sent = []

    def fake_urlopen(req, timeout=None):
        sent.append(json.loads(req.data))
        client.post("/api/token-usage", json=sent[-1])

    with patch.object(hook.urllib.request, "urlopen", fake_urlopen):
        hook.main()
    return sent


def _dispatch(env, monkeypatch, client, tmp_path, repo="owner/a", wrapup=False):
    calls = []

    def spawn(step, issue, repo_, *, cwd, baseline_note, **kw):
        # Mirror _spawn_agent: the child env carries COMMANDER_RUN_ID.
        monkeypatch.setenv("COMMANDER_RUN_ID", dr._CURRENT.run_id)
        monkeypatch.setenv("COMMANDER_PROJECT", repo_)
        time.sleep(0.01)
        dr.report_usage(input_tokens=1000, output_tokens=250, duration_s=42.0)
        _run_hook(monkeypatch, client, tmp_path)
        calls.append(step)
        return True, "ok"

    run = dr.DispatchRun(run_id="run2695", sprint_label="sprint-77", tickets=[5], repo=repo)
    if wrapup:
        run.sprint_branch = "sprint/sprint-77"
    with patch.object(dr, "_open_sprint_pr", return_value=None):
        dr.execute_run(run, repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None)
    return run, calls


def test_run_stats_report_coder_seconds_and_tokens(env, monkeypatch, tmp_path):
    c = _client()
    run, calls = _dispatch(env, monkeypatch, c, tmp_path)
    assert "coder" in calls
    j = c.get("/api/sprints/sprint-77/run-stats", params={"project": "owner/a"}).json()
    assert j["has_runs"] is True
    assert j["agent_seconds"]["coder"] == 42      # real reported duration, not 0
    assert j["agent_seconds"]["tester"] == 42
    # 2 steps * (1000 + 250)
    assert j["total_tokens"] == 2500


def test_input_and_output_tokens_stored_separately_keyed_by_run(env, monkeypatch, tmp_path):
    c = _client()
    _dispatch(env, monkeypatch, c, tmp_path)
    with env.get_conn() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM agent_runs WHERE sprint_label='sprint-77'")]
    assert rows
    for r in rows:
        assert r["dispatch_run_id"] == "run2695"
        assert r["project"] == "owner/a"
        assert r["input_tokens"] == 1000 and r["output_tokens"] == 250


def test_seconds_fall_back_to_measured_wall_time_not_zero(env, monkeypatch, tmp_path):
    c = _client()
    run = dr.DispatchRun(run_id="r2", sprint_label="sprint-78", tickets=[1], repo="owner/a")
    dr.execute_run(run, repo_root=tmp_path, cwd=tmp_path,
                   spawn=lambda *a, **k: (time.sleep(0.05) or (True, "ok")), verify=None)
    j = c.get("/api/sprints/sprint-78/run-stats", params={"project": "owner/a"}).json()
    assert j["agent_seconds"]["coder"] > 0


def test_usage_parsed_from_agent_json_envelope():
    out = 'noise\n{"type":"result","duration_ms":3500,"usage":{"input_tokens":7,"output_tokens":9}}'
    u = dr.usage_from_envelope(out)
    assert u == {"input_tokens": 7, "output_tokens": 9, "duration_s": 3.5}


def test_hook_token_rows_carry_run_id(env, monkeypatch, tmp_path):
    c = _client()
    _dispatch(env, monkeypatch, c, tmp_path)
    with env.get_conn() as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM token_usage")]
    assert rows
    assert all(r["run_id"] == "run2695" for r in rows)


def test_reviewer_and_documentor_report_nonzero_seconds(env, monkeypatch, tmp_path):
    c = _client()
    _dispatch(env, monkeypatch, c, tmp_path, wrapup=True)
    j = c.get("/api/sprints/sprint-77/run-stats", params={"project": "owner/a"}).json()
    assert j["agent_seconds"]["reviewer"] > 0
    assert j["agent_seconds"]["documenter"] > 0
    assert j["agent_seconds"]["tester"] > 0


def test_telemetry_not_leaked_to_other_project(env, monkeypatch, tmp_path):
    c = _client()
    _dispatch(env, monkeypatch, c, tmp_path, repo="owner/a")
    j = c.get("/api/sprints/sprint-77/run-stats", params={"project": "owner/b"}).json()
    assert j["has_runs"] is False
    assert j.get("total_tokens", 0) == 0
