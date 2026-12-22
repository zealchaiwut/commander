"""AC tests for #3022 repair audit log and undo (in-process, no live HTTP)."""
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "apps" / "dashboard"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import db  # noqa: E402
from routers import autopilot as api  # noqa: E402
from services.sprint_manager import autopilot_runner as ar  # noqa: E402
from services.sprint_manager.repair import audit  # noqa: E402

BODY = [{"project": "o/a", "sprints": ["sprint-1"]}]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    app = FastAPI()
    app.include_router(api.router)
    rec = ar.new_run_record(BODY, {})
    ar.save_run(rec, tmp_path)
    with patch.object(api, "_repo_root", return_value=tmp_path):
        yield TestClient(app), rec["autopilot_id"], tmp_path


def test_ac1_table_columns(env):
    with db.get_conn() as c:
        db._create_repair_actions_table(c)
        cols = [r[1] for r in c.execute("PRAGMA table_info(repair_actions)")]
    assert cols == ["id", "autopilot_id", "project", "sprint", "ticket", "level", "kind", "detail",
                    "evidence_links", "commit_sha", "undoable", "created_at", "undone_at"]


def test_ac2_kinds_and_undoable(env):
    _, ap, _ = env
    assert set(audit.KINDS) == {"infra", "gate", "quarantine", "retry", "revert", "park", "fixer", "rebase"}
    for k in audit.KINDS:
        i = audit.record(ap, "o/a", "sprint-1", "L1", k, evidence_links=["http://x"])
        a = audit.get_action(i)
        assert a["undoable"] == (k in {"quarantine", "revert", "park", "fixer"})
        assert a["evidence_links"] == ["http://x"]
    with pytest.raises(ValueError):
        audit.record(ap, "o/a", "s", "L1", "bogus")


def test_ac3_actions_paged_newest_last(env):
    c, ap, _ = env
    ids = [audit.record(ap, "o/a", "sprint-1", "L1", "infra") for _ in range(5)]
    r = c.get(f"/api/autopilot/{ap}/actions?limit=2&offset=0").json()
    assert [a["id"] for a in r["actions"]] == ids[:2] and r["total"] == 5
    r = c.get(f"/api/autopilot/{ap}/actions?limit=2&offset=4").json()
    assert [a["id"] for a in r["actions"]] == ids[4:]
    full = c.get(f"/api/autopilot/{ap}/actions").json()["actions"]
    assert full[-1]["id"] == max(ids)


def _git(cwd, *a):
    return subprocess.run(["git", "-C", str(cwd), *a], check=True, capture_output=True, text=True).stdout.strip()


def _repo(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path / "r")], check=True)
    r = tmp_path / "r"
    _git(r, "config", "user.email", "t@t"); _git(r, "config", "user.name", "t")
    (r / "f.txt").write_text("base\n")
    _git(r, "add", "."); _git(r, "commit", "-qm", "base")
    return r


def test_ac3_undo_quarantine_commits_removal(env):
    c, ap, tmp = env
    r = _repo(tmp)
    q = r / "quarantine.json"
    q.write_text(json.dumps({"t::a": {}, "t::b": {}}))
    _git(r, "add", "."); _git(r, "commit", "-qm", "q")
    i = audit.record(ap, "o/a", "sprint-1", "L1", "quarantine",
                     detail={"quarantine_file": str(q), "repo_path": str(r), "ids": ["t::a"]})
    before = _git(r, "rev-parse", "HEAD")
    resp = c.post(f"/api/repairs/{i}/undo")
    assert resp.status_code == 200
    assert _git(r, "rev-parse", "HEAD") != before
    assert json.loads(q.read_text()) == {"t::b": {}}
    assert audit.get_action(i)["undone_at"]


def test_ac3_undo_revert_and_fixer_git_revert(env):
    c, ap, tmp = env
    r = _repo(tmp)
    (r / "f.txt").write_text("fixed\n")
    _git(r, "commit", "-qam", "fixer")
    sha = _git(r, "rev-parse", "HEAD")
    for kind in ("fixer", "revert"):
        i = audit.record(ap, "o/a", "sprint-1", "L2", kind, commit_sha=sha, detail={"repo_path": str(r)})
        assert c.post(f"/api/repairs/{i}/undo").status_code == 200
        _git(r, "revert", "--no-edit", "HEAD")  # restore state for the next kind
    assert (r / "f.txt").read_text() == "fixed\n"


def test_ac3_undo_park_moves_to_draft(env):
    c, ap, _ = env
    i = audit.record(ap, "o/a", "sprint-1", "L3", "park", ticket=7, detail={"draft_sprint": "sprint-9"})
    with patch("github_client.assign_sprint_by_label") as m:
        assert c.post(f"/api/repairs/{i}/undo").status_code == 200
    m.assert_called_once_with(7, "sprint-9", repo_name="o/a")


@pytest.mark.parametrize("kind", ["infra", "gate", "retry", "rebase"])
def test_ac4_non_undoable_409(env, kind):
    c, ap, _ = env
    i = audit.record(ap, "o/a", "sprint-1", "L1", kind)
    assert c.post(f"/api/repairs/{i}/undo").status_code == 409
    assert audit.get_action(i)["undone_at"] is None


def test_ac4_undo_logged_and_idempotent(env):
    c, ap, _ = env
    i = audit.record(ap, "o/a", "sprint-1", "L3", "park", ticket=7, detail={"draft_sprint": "sprint-9"})
    with patch("github_client.assign_sprint_by_label") as m:
        assert c.post(f"/api/repairs/{i}/undo").status_code == 200
        n = audit.count_actions(ap)
        assert n == 2  # original + undo log row
        assert c.post(f"/api/repairs/{i}/undo").status_code == 200
    assert m.call_count == 1 and audit.count_actions(ap) == n


def test_unknown_action_404(env):
    c, _, _ = env
    assert c.post("/api/repairs/9999/undo").status_code == 404
