"""#3106 OV4: skip a Not ready sprint. In-process TestClient, no live HTTP."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

import db  # noqa: E402
import github_client as gc  # noqa: E402
from routers import overview  # noqa: E402

REPO = "o/alpha"


def _issue(n, sprint, body="no criteria here", labels=(), title="t", ts="2026-01-01T00:00:00Z"):
    return {"number": n, "title": title, "state": "open", "body": body, "updatedAt": ts,
            "labels": [{"name": sprint}] + [{"name": l} for l in labels]}


@pytest.fixture
def world(monkeypatch):
    db.init_db()
    with db.get_conn() as c:
        c.execute("DELETE FROM skipped_sprints"); c.commit()
    state = {"issues": [_issue(1, "sprint-5")]}
    monkeypatch.setattr(gc, "cached_open_issues_with_body", lambda repo: list(state["issues"]))
    monkeypatch.setattr(gc, "list_all_open_issues", lambda repo_name=None: list(state["issues"]))
    monkeypatch.setattr(gc, "list_issues", lambda *a, **k: [])
    monkeypatch.setattr(db, "list_sprints_lifecycle", lambda: [])
    monkeypatch.setattr(overview.projects_module, "load_projects", lambda: [{"repo": REPO}])
    monkeypatch.setattr(overview, "_running_pairs", lambda: set())
    overview._invalidate_snapshots()
    yield state
    with db.get_conn() as c:
        c.execute("DELETE FROM skipped_sprints"); c.commit()


@pytest.fixture
def client(world):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    app = FastAPI(); app.include_router(overview.router)
    return TestClient(app)


def _nr(rows):
    return [r for r in rows if r["kind"] == "not_ready"]


def test_ac1_skip_action_on_not_ready_with_immediate_effect(client, world):
    rows = overview._project_rows({"repo": REPO})
    nr = _nr(rows)
    assert nr, rows
    types = [a["type"] for a in nr[0]["actions"]]
    assert "skip" in types and "fix_readiness" in types
    assert types.index("skip") < types.index("fix_readiness")
    a = next(a for a in nr[0]["actions"] if a["type"] == "skip")
    r = client.post(a["url"], json=a["body"])
    assert r.status_code == 200
    assert _nr(client.get("/api/overview/attention").json()["rows"]) == []  # immediate
    # undo restores (toast Undo uses unskip)
    assert client.post("/api/overview/unskip", json=a["body"]).status_code == 200
    assert len(_nr(client.get("/api/overview/attention").json()["rows"])) == 1


def test_ac2_skipped_leave_list_and_every_count(client, world):
    before = client.get("/api/overview/attention").json()
    assert before["count"] == 1
    client.post("/api/overview/skip", json={"project": REPO, "sprint": "sprint-5"})
    after = client.get("/api/overview/attention").json()
    assert after["count"] == 0 and after["needs_attention_count"] == 0
    assert after["rows"] == [] and after["summary"]["attention"] == 0
    assert after["needs_attention_by_repo"].get(REPO, 0) == 0
    from routers import counts_service
    assert counts_service.attention_counts()["total"] == 0  # sidebar badge / status / phone source
    assert counts_service.needs_attention_count(REPO) == 0


def test_ac3_skipped_line_data_lists_skipped(client, world):
    client.post("/api/overview/skip", json={"project": REPO, "sprint": "sprint-5"})
    sk = client.get("/api/overview/attention").json()["skipped"]
    assert sk == [{"repo": REPO, "project": sk[0]["project"], "sprint": "sprint-5"}]
    r = client.post("/api/overview/unskip", json={"project": REPO, "sprint": "sprint-5"})  # Bring back
    assert r.status_code == 200
    d = client.get("/api/overview/attention").json()
    assert d["skipped"] == [] and d["count"] == 1


@pytest.mark.parametrize("change", ["add", "remove", "edit", "estimate"])
def test_ac4_skip_lapses_when_tickets_change(client, world, change):
    world["issues"] = [_issue(1, "sprint-5"), _issue(2, "sprint-5")]
    client.post("/api/overview/skip", json={"project": REPO, "sprint": "sprint-5"})
    assert client.get("/api/overview/attention").json()["count"] == 0
    iss = world["issues"]
    if change == "add":
        iss.append(_issue(3, "sprint-5"))
    elif change == "remove":
        iss.pop()
    elif change == "edit":
        iss[0]["body"] = "edited body"
    else:
        iss[0]["labels"].append({"name": "size-L"})
    overview._invalidate_snapshots()
    d = client.get("/api/overview/attention").json()
    assert d["count"] == 1 and d["skipped"] == []


def test_ac4_unchanged_tickets_stay_skipped(client, world):
    client.post("/api/overview/skip", json={"project": REPO, "sprint": "sprint-5"})
    overview._invalidate_snapshots()
    assert client.get("/api/overview/attention").json()["count"] == 0


def test_ac5_stored_server_side_survives_restart(client, world):
    client.post("/api/overview/skip", json={"project": REPO, "sprint": "sprint-5"})
    # a fresh connection straight from SQLite (what a restarted server sees)
    import sqlite3
    con = sqlite3.connect(str(db.DB_PATH))
    rows = con.execute("SELECT project, sprint FROM skipped_sprints").fetchall()
    con.close()
    assert rows == [(REPO, "sprint-5")]
    from routers import counts_service
    assert counts_service.attention_counts()["total"] == 0


def test_ac6_skip_only_hides_reminder_sprint_still_in_plan(client, world):
    client.post("/api/overview/skip", json={"project": REPO, "sprint": "sprint-5"})
    # the raw row builder (what Plan-side logic sees) still reports the sprint
    assert _nr(overview._project_rows({"repo": REPO}))
    assert [i["number"] for i in gc.cached_open_issues_with_body(REPO)] == [1]


def test_ac7_uat_and_failed_rows_have_no_skip(client, world, monkeypatch):
    world["issues"] = [_issue(7, "sprint-6", body="## Acceptance Criteria\n- [ ] x", labels=["needs-rework"])]
    rows = overview._project_rows({"repo": REPO})
    failed = [r for r in rows if r["kind"] == "failed"]
    assert failed and all("skip" not in [a["type"] for a in r["actions"]] for r in rows if r["kind"] != "not_ready")
    r = client.post("/api/overview/skip", json={"project": REPO, "sprint": "sprint-6"})
    assert r.status_code == 404
    assert client.post("/api/overview/skip", json={"project": REPO, "sprint": "sprint-99"}).status_code == 404
    assert len(client.get("/api/overview/attention").json()["rows"]) == len(rows)


def test_frontend_behaviour_node(tmp_path):
    js = ROOT / "tests" / "frontend" / "skip-not-ready-3106.test.mjs"
    r = subprocess.run(["node", "--test", str(js)], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
