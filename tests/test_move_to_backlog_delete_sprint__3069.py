"""Issue #3069 — assign / move-to-backlog / delete-sprint act on the chosen project."""
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
import github_client  # noqa: E402
import server  # noqa: E402

REPOS = {"o/commander": "commander", "o/perf": "perf"}


class FakeGH:
    """Two repos sharing issue number 2341; records every edit command."""

    def __init__(self):
        self.labels = {"o/commander": {"sprint-190"}, "o/perf": {"sprint-190"}}
        self.cmds = []

    def get_issue(self, n, repo_name=None):
        assert repo_name, "get_issue called without repo_name"
        return {"number": n, "labels": [{"name": l} for l in self.labels[repo_name]]}

    def run(self, *args):
        a = list(args)
        if a[:2] == ["issue", "edit"]:
            repo = a[a.index("--repo") + 1]
            self.cmds.append((repo, a))
            for i, x in enumerate(a):
                if x == "--remove-label":
                    self.labels[repo].discard(a[i + 1])
                if x == "--add-label":
                    self.labels[repo].add(a[i + 1])
        return ""


@pytest.fixture
def gh():
    fake = FakeGH()
    with patch.object(github_client, "get_issue", fake.get_issue), \
         patch.object(github_client, "_run", fake.run), \
         patch.object(github_client, "_refuse_if_sprint_running", lambda *a, **k: None), \
         patch("project_resolver.resolve_project_repo", lambda p: p if p in REPOS else (_ for _ in ()).throw(ValueError(p))):
        yield fake


@pytest.fixture
def client():
    return TestClient(server.app, raise_server_exceptions=False)


def test_ac1_missing_project_is_422(client, gh):
    r = client.post("/api/sprint-planning/assign", json={"issue": 2341, "sprint": None})
    assert r.status_code == 422
    assert gh.cmds == []


def test_ac1_ac3_ac7_only_chosen_project_changes(client, gh):
    r = client.post("/api/sprint-planning/assign", json={"issue": 2341, "sprint": None, "project": "o/perf"})
    assert r.status_code == 200, r.text
    assert gh.labels["o/perf"] == {"backlog"}          # AC3: sprint removed, backlog added
    assert gh.labels["o/commander"] == {"sprint-190"}  # AC7: untouched
    assert all(repo == "o/perf" for repo, _ in gh.cmds)


def test_ac1_assign_by_label_passes_repo(client, gh):
    r = client.post("/api/sprint-planning/assign", json={"issue": 2341, "sprint_label": "sprint-191", "project": "o/perf"})
    assert r.status_code == 200, r.text
    assert gh.labels["o/commander"] == {"sprint-190"}
    assert all(repo == "o/perf" for repo, _ in gh.cmds)


def test_ac3_assign_sprint_by_label_none_adds_backlog(gh):
    github_client.assign_sprint_by_label(2341, None, repo_name="o/perf")
    assert gh.labels["o/perf"] == {"backlog"}
    assert gh.labels["o/commander"] == {"sprint-190"}


# ---- delete sprint -------------------------------------------------------

def _delete(client, issues, update, running=False, tmp=None):
    deleted = []
    from routers import sprint_history_service
    with patch.object(server, "_project_root_path", lambda p: tmp), \
         patch.object(server, "_commander_dir", lambda r: tmp), \
         patch.object(server, "_is_sprint_running", lambda *a, **k: running), \
         patch.object(server, "_get_sprint_issues", lambda p, l: issues), \
         patch.object(sprint_history_service, "record_deleted_sprint", lambda *a, **k: None), \
         patch.object(github_client, "update_labels", update), \
         patch.object(github_client, "delete_label", lambda *a, **k: deleted.append(a)):
        r = client.delete("/api/sprints/sprint-190?project=o/perf")
    return r, deleted


def test_ac4_delete_moves_tickets_to_backlog(client, tmp_path):
    calls = []
    r, deleted = _delete(client, [{"number": 7, "labels": [{"name": "sprint-190"}]}],
                         lambda n, add, remove, repo_name=None: calls.append((n, add, remove, repo_name)), tmp=tmp_path)
    assert r.status_code == 200, r.text
    assert calls == [(7, ["backlog"], ["sprint-190"], "o/perf")]
    assert deleted


def test_ac5_running_sprint_cannot_be_deleted(client, tmp_path):
    calls = []
    r, deleted = _delete(client, [{"number": 7, "labels": []}], lambda *a, **k: calls.append(a), running=True, tmp=tmp_path)
    assert r.status_code == 409
    assert calls == [] and deleted == []


def test_ac6_partial_failure_lists_tickets_and_keeps_label(client, tmp_path):
    def upd(n, add, remove, repo_name=None):
        if n == 8:
            raise subprocess.CalledProcessError(1, "gh", stderr="boom")
    r, deleted = _delete(client, [{"number": 7, "labels": []}, {"number": 8, "labels": []}], upd, tmp=tmp_path)
    body = r.json()
    assert r.status_code == 200
    assert deleted == []
    assert body["label_kept"] == "sprint-190"
    assert any("#8" in e for e in body["errors"])


@pytest.mark.skipif(not shutil.which("node"), reason="node required")
def test_frontend_behaviour_ac2_ac4_ac5_ac6():
    r = subprocess.run(["node", "--test", "tests/frontend/move-delete-3069.test.mjs"], cwd=ROOT,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-1500:]
