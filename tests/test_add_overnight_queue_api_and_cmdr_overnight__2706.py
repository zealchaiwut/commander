"""Issue #2706 — overnight queue API, cmdr overnight, report, status. In-process only, no live HTTP."""
import io
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cmdr  # noqa: E402

from routers import overnight_queue as api  # noqa: E402
from routers import status as status_router  # noqa: E402
from services.sprint_manager import overnight_queue as oq  # noqa: E402
from services.sprint_manager import overnight_queue_service as svc  # noqa: E402


class FakeOps:
    def __init__(self):
        self.calls = []

    def ops(self):
        def pf(s): self.calls.append(("pf", s)); return {"ok": True}
        def bs(s, tickets=None): self.calls.append(("bs", s)); return {"ok": True, "tickets": [1], "failed": []}
        def cc(p, t): return p + ".1"
        def comp(s, u): self.calls.append(("complete", s)); return {"ok": True, "merged": 1}
        return oq.QueueOps(preflight_fix=pf, babysit=bs, create_child=cc, complete=comp,
                           label_needs_human=lambda t: None)


@pytest.fixture
def env(tmp_path, monkeypatch):
    fake = FakeOps()
    monkeypatch.setattr(api, "_repo_root", lambda: tmp_path)
    monkeypatch.setattr(api, "_build_ops", lambda project, signoff: fake.ops())
    monkeypatch.setattr(api, "_usage", lambda since="": {})
    app = FastAPI()  # no lifespan
    app.include_router(api.router)
    return TestClient(app), tmp_path, fake


def _wait_state(c, qid, want, t=5):
    end = time.time() + t
    while time.time() < end:
        d = c.get(f"/api/overnight-queue/{qid}").json()
        if d["state"] == want:
            return d
        time.sleep(0.05)
    return d


def test_ac1_create_returns_queue_id(env):
    c, _, fake = env
    r = c.post("/api/overnight-queue", json={"project": "o/r", "sprints": ["s1", "s2"], "signoff": True,
                                             "stop_after": "07:00", "max_child_retries": 2})
    assert r.status_code == 200 and r.json()["queue_id"]
    d = _wait_state(c, r.json()["queue_id"], "done")
    assert d["state"] == "done" and d["completed"] == 2
    assert [x[1] for x in fake.calls if x[0] == "complete"] == ["s1", "s2"]


@pytest.mark.parametrize("payload", [
    {"sprints": ["s1"]},
    {"project": "o/r", "sprints": ["s1"], "stop_after": "25:99"},
    {"project": "o/r", "sprints": ["s1"], "stop_after": "7am"},
    {"project": "o/r", "sprints": ["s1"], "max_child_retries": -1},
    {"project": "o/r", "sprints": "everything"},
    {"project": "o/r", "sprints": 5},
])
def test_ac2_invalid_payload_422(env, payload):
    c, _, _ = env
    assert c.post("/api/overnight-queue", json=payload).status_code == 422


def test_ac3_all_ready_resolves_ready_sprints(env, monkeypatch):
    c, tmp, fake = env
    import github_client, project_resolver
    from routers import sprint_preflight
    from services.sprint_manager import ticket_retry
    monkeypatch.setattr(project_resolver, "resolve_project_repo", lambda p: "o/r")
    monkeypatch.setattr(github_client, "list_sprint_labels",
                        lambda repo_name=None: ["sprint-1", "sprint-2", "sprint-3", "sprint-1.1"])
    monkeypatch.setattr(ticket_retry, "open_issue_numbers_for_label",
                        lambda gc, label, repo: [] if label == "sprint-3" else [1])
    monkeypatch.setattr(sprint_preflight, "get_sprint_preflight",
                        lambda label, project: {"ok": label != "sprint-2", "readiness": {}})
    r = c.post("/api/overnight-queue", json={"project": "o/r", "sprints": "all_ready"})
    assert r.status_code == 200
    d = c.get(f"/api/overnight-queue/{r.json()['queue_id']}").json()
    assert [s["sprint"] for s in d["sprints"]] == ["sprint-1"]


def test_ac4_get_status_and_404(env):
    c, tmp, _ = env
    rec = svc.create_queue(project="o/r", sprints=["a", "b"], signoff=False, stop_after=None,
                           max_child_retries=2, repo_root=tmp, ops=None)
    d = c.get(f"/api/overnight-queue/{rec['queue_id']}").json()
    assert d["state"] == "queued" and [s["status"] for s in d["sprints"]] == ["pending", "pending"]
    assert c.get("/api/overnight-queue/does-not-exist").status_code == 404


def test_ac5_stop_halts_and_idempotent(env):
    c, tmp, _ = env
    rec = svc.create_queue(project="o/r", sprints=["a", "b"], signoff=False, stop_after=None,
                           max_child_retries=2, repo_root=tmp, ops=None)
    qid = rec["queue_id"]
    r = c.post(f"/api/overnight-queue/{qid}/stop")
    assert r.status_code == 200 and r.json()["state"] == "stopped"
    assert c.post(f"/api/overnight-queue/{qid}/stop").json()["state"] == "stopped"
    d = c.get(f"/api/overnight-queue/{qid}").json()
    assert d["state"] == "stopped" and {s["status"] for s in d["sprints"]} == {"stopped"}
    assert oq.stop_flag_path("o/r", tmp).exists()
    assert c.post("/api/overnight-queue/nope/stop").status_code == 404


def test_ac5b_stop_flag_prevents_new_sprint(env):
    _, tmp, _ = env
    f = FakeOps()
    oq.request_stop("o/r", tmp)
    cfg = oq.QueueConfig(project="o/r", sprints=["a"], repo_root=tmp)
    st = oq.OvernightQueue(cfg, f.ops()).run()
    assert st.status == "stopped" and f.calls == []


def test_ac6_stop_after_passed_starts_nothing(env):
    _, tmp, _ = env
    f = FakeOps()
    now = datetime(2026, 1, 1, 8, 0)
    cfg = oq.QueueConfig(project="o/r", sprints=["a"], repo_root=tmp,
                         stop_after=svc.resolve_stop_after("07:00", datetime(2026, 1, 1, 6, 0)))
    st = oq.OvernightQueue(cfg, f.ops(), now_fn=lambda: now).run()
    assert st.status == "stopped" and st.stop_reason == oq.STOP_STOP_AFTER and f.calls == []


def test_ac7_report_markdown_sections(env):
    c, tmp, _ = env
    rec = svc.create_queue(project="o/r", sprints=["a"], signoff=False, stop_after=None,
                           max_child_retries=2, repo_root=tmp, ops=None)
    r = c.get(f"/api/overnight-queue/{rec['queue_id']}/report")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")
    body = r.text
    for h in ("Sprint Results", "Merged PRs", "Child Sprints", "Needs-Human Tickets", "Spec Edits", "Usage"):
        assert f"## {h}" in body
    sec = body.split("## Merged PRs")[1].split("##")[0]
    assert "none" in sec
    assert "- a: pending" in body
    assert c.get("/api/overnight-queue/nope/report").status_code == 404


def test_ac7b_report_renders_content():
    view = {"queue_id": "q", "project": "p", "state": "done", "completed": 1, "total": 1,
            "sprints": [{"sprint": "s1", "status": "done"}],
            "engine": {"child_sprints": ["s1.1"], "needs_human": [7]}}
    out = svc.render_report(view, merged_prs=[{"number": 5, "title": "T"}],
                            spec_edits=[{"issue": 3, "summary": "x"}],
                            usage={"duration_s": 60, "input_tokens": 10, "output_tokens": 20})
    assert "#5 T" in out and "- s1.1" in out and "- #7" in out and "#3: x" in out
    assert "Time: 60s" in out and "10 in / 20 out" in out


# ---- CLI (urlopen stubbed) ----
class Resp:
    def __init__(self, b): self._b, self.status = b, 200
    def read(self): return self._b
    def __iter__(self): return iter(self._b.splitlines(keepends=True))
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Stub:
    def __init__(self): self.calls = []
    def __call__(self, req, timeout=None):
        path = req.full_url.split("http://stub")[1]
        self.calls.append((req.get_method(), path, req.data))
        if path == "/api/overnight-queue":
            return Resp(b'{"queue_id": "q123"}')
        if path.endswith("/report"):
            return Resp(b"# Overnight queue q123\n\n## Usage\n- none\n")
        if path.endswith("/stop"):
            return Resp(b'{"state": "stopped"}')
        if path == "/api/version":
            return Resp(b'{"capabilities": []}')
        return Resp(json.dumps({"queue_id": "q123", "state": "running", "completed": 1, "total": 2,
                                "sprints": [{"sprint": "s1", "status": "done"},
                                            {"sprint": "s2", "status": "running"}]}).encode())


def run_cli(monkeypatch, argv, capsys=None):
    stub = Stub()
    monkeypatch.setattr(cmdr.urllib.request, "urlopen", stub)
    out = io.StringIO()
    code = cmdr.main(argv, env={"COMMANDER_URL": "http://stub", "COMMANDER_PROJECT": "o/r",
                                "COMMANDER_API_TOKEN": "t"}, out=out)
    return code, (capsys.readouterr().out if capsys else "") + out.getvalue(), stub


def test_ac8_cli_start_status_stop_report(monkeypatch, capsys):
    code, out, stub = run_cli(monkeypatch, ["overnight", "start", "--sprints", "all_ready", "--stop-after", "07:00"], capsys)
    assert code == 0 and out.strip() == "q123"
    m, p, body = [c for c in stub.calls if c[1] == "/api/overnight-queue"][0]
    assert m == "POST" and json.loads(body)["sprints"] == "all_ready" and json.loads(body)["stop_after"] == "07:00"
    code, out, stub = run_cli(monkeypatch, ["overnight", "status", "q123"], capsys)
    assert code == 0 and "s2: running" in out and ("GET", "/api/overnight-queue/q123", None) in stub.calls
    code, out, stub = run_cli(monkeypatch, ["overnight", "stop", "q123"], capsys)
    assert code == 0 and ("POST", "/api/overnight-queue/q123/stop") in [c[:2] for c in stub.calls]
    code, out, stub = run_cli(monkeypatch, ["overnight", "report", "q123"], capsys)
    assert code == 0 and "## Usage" in out
    code, out, stub = run_cli(monkeypatch, ["overnight", "status"], capsys)
    assert code != 0


def test_ac9_status_includes_active_queue(env, monkeypatch):
    c, tmp, _ = env
    from routers import sprints
    monkeypatch.setattr(sprints, "_commander_repo_root", lambda: tmp)
    svc.create_queue(project="o/r", sprints=["a", "b", "c"], signoff=False, stop_after=None,
                     max_child_retries=2, repo_root=tmp, ops=None)
    assert status_router._active_overnight_queue() == {"id": svc.list_queues(tmp)[0]["queue_id"],
                                                       "completed": 0, "total": 3}
    app = FastAPI()
    app.include_router(status_router.router)
    monkeypatch.setattr(status_router.status_service, "build_status", lambda: {})
    monkeypatch.setattr(status_router.status_projects, "build_projects_status", lambda a, p: {})
    q = TestClient(app).get("/api/status").json()["overnight_queue"]
    assert q["total"] == 3 and q["completed"] == 0
    c.post(f"/api/overnight-queue/{q['id']}/stop")
    assert TestClient(app).get("/api/status").json()["overnight_queue"] is None
