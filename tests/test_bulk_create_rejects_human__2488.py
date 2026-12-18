"""Issue #2488 — bulk create rejects human-only requirements (behavioral)."""
import asyncio
import json
import logging
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))


@pytest.fixture()
def srv():
    sys.modules.pop("server", None)
    import server as s
    return s


class _FakeProc:
    returncode = 0

    def __init__(self, out):
        self._out = out

    async def communicate(self):
        return self._out.encode(), b""

    def kill(self):
        pass


def _job(n=2):
    return {
        "job_id": "j2488", "repo": "o/r", "status": "running", "concurrency": 1,
        "default_labels": [], "allowed_labels": [],
        "tickets": [{"index": i, "prompt": f"p{i}", "state": "pending"} for i in range(n)],
    }


def _run_ba(srv, job, output, captured=None):
    srv._bulk_jobs[job["job_id"]] = job

    async def fake_exec(*cmd, **kw):
        if captured is not None:
            captured.append(cmd)
        return _FakeProc(output)

    async def go():
        with patch("asyncio.create_subprocess_exec", fake_exec), \
             patch.object(srv, "_persist_bulk_job", lambda j: None):
            await srv._run_single_ba_ticket(job["job_id"], 0, "do thing", "o/r", [])

    asyncio.run(go())
    return job["tickets"][0]


def test_prompt_requests_feasibility_fields(srv):
    cmds = []
    _run_ba(srv, _job(), json.dumps({"title": "t", "body": "b", "agent_feasible": True}), cmds)
    prompt = cmds[0][-1]
    for f in ("agent_feasible", "human_reason", "human_steps"):
        assert f in prompt


def test_infeasible_ends_rejected_human(srv):
    out = json.dumps({"title": "t", "body": "b", "agent_feasible": False,
                      "human_reason": "needs Slack credentials", "human_steps": ["Create app"]})
    t = _run_ba(srv, _job(), out)
    assert t["state"] == "rejected_human"
    assert t["error"] == "Needs a human: needs Slack credentials"
    assert t["human_steps"] == ["Create app"]


def test_feasible_is_draft_ready(srv):
    t = _run_ba(srv, _job(), json.dumps({"title": "t", "body": "b", "agent_feasible": True}))
    assert t["state"] == "draft_ready"


@pytest.mark.parametrize("extra", [{}, {"agent_feasible": "no"}, {"agent_feasible": None}])
def test_missing_or_invalid_is_feasible_and_warns(srv, caplog, extra):
    with caplog.at_level(logging.WARNING):
        t = _run_ba(srv, _job(), json.dumps({"title": "t", "body": "b", **extra}))
    assert t["state"] == "draft_ready"
    assert any(r.levelno == logging.WARNING and "agent_feasible" in r.getMessage()
               for r in caplog.records)


def test_flusher_never_posts_rejected(srv):
    job = _job(1)
    job["tickets"][0].update(state="rejected_human", human_reason="x", error="Needs a human: x")
    srv._bulk_jobs[job["job_id"]] = job
    calls = []

    async def go():
        with patch.object(srv, "_persist_bulk_job", lambda j: None), \
             patch("subprocess.run", side_effect=lambda *a, **k: calls.append(a)), \
             patch("asyncio.create_subprocess_exec", side_effect=lambda *a, **k: calls.append(a)):
            await asyncio.wait_for(srv._bulk_flusher(job["job_id"]), 10)

    asyncio.run(go())
    assert [c for c in calls if "gh" in str(c) or "create" in str(c)] == []
    assert job["tickets"][0]["state"] == "rejected_human"
    assert not job["tickets"][0].get("issue_number")


def _client(srv, job):
    srv._bulk_jobs[job["job_id"]] = job
    return TestClient(srv.app)


def _mixed():
    job = _job(2)
    job["tickets"][0].update(state="draft_ready", title="t", body="b")
    job["tickets"][1].update(state="rejected_human", prompt="Create Slack app",
                             human_reason="needs credentials",
                             human_steps=["Create the app"], error="Needs a human: needs credentials")
    return job


def test_post_selected_rejected_index_422(srv):
    c = _client(srv, _mixed())
    with patch.object(srv, "_persist_bulk_job", lambda j: None):
        r = c.post("/api/tickets/bulk/j2488/post-selected", json={"tickets": [{"index": 1}]})
    assert r.status_code == 422
    assert "1" in r.text and "needs credentials" in r.text


def test_get_job_lists_rejected_and_counts(srv):
    c = _client(srv, _mixed())
    d = c.get("/api/tickets/bulk/j2488").json()
    assert d["rejected"] == [{"index": 1, "prompt": "Create Slack app",
                              "human_reason": "needs credentials",
                              "human_steps": ["Create the app"]}]
    assert d["summary"]["rejected"] == 1
    assert d["summary"]["total"] == 2
