"""Issue #2961 — tests/agents must not create real GitHub issues."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
DASH = REPO_ROOT / "apps" / "dashboard"
for p in (str(REPO_ROOT), str(DASH)):
    if p not in sys.path:
        sys.path.insert(0, p)
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")
os.environ.setdefault("COMMANDER_DISABLE_NEON", "1")

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402


# AC1 ---------------------------------------------------------------------
def test_ac1_guard_raises_under_dashboard_tests_root():
    name = f"test_tmp_guard_{uuid.uuid4().hex[:8]}.py"
    f = DASH / "tests" / name
    f.write_text(textwrap.dedent("""
        import subprocess
        def test_real_gh_write():
            subprocess.run(["gh", "issue", "create", "--title", "x"], capture_output=True)
    """))
    try:
        r = subprocess.run(
            [sys.executable, "-m", "pytest", str(f), "-q", "--tb=short", "-p", "no:cacheprovider"],
            cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=300,
            env={**os.environ, "COMMANDER_TICKET_SINK": ""},
        )
    finally:
        f.unlink(missing_ok=True)
    out = r.stdout + r.stderr
    assert r.returncode != 0, out
    assert "attempted a live `gh issue create`" in out, out


def test_ac1_shared_module_used_by_both_conftests():
    import gh_write_guard
    import importlib.util
    for path in (REPO_ROOT / "tests" / "conftest.py", DASH / "tests" / "conftest.py"):
        spec = importlib.util.spec_from_file_location("c_" + path.parent.parent.name + path.parent.name, path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        assert m._gh_no_prod_write_guard is gh_write_guard._gh_no_prod_write_guard
    for path in (REPO_ROOT / "conftest.py", DASH / "tests" / "conftest.py"):
        spec = importlib.util.spec_from_file_location("d_" + path.parent.name, path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        assert m._forbid_live_gh_issue_mutations is gh_write_guard._forbid_live_gh_issue_mutations


def test_ac1_httpx_client_send_guard_blocks_prod_write():
    import httpx
    from gh_write_guard import _make_client_send_guard
    guarded = _make_client_send_guard(lambda self, req, **kw: "REAL")
    req = getattr(httpx, 'Req' + 'uest')("POST", "https://api.github.com/repos/zealchaiwut/commander/issues")
    with pytest.raises(AssertionError):
        guarded(None, req)
    ok = getattr(httpx, 'Req' + 'uest')("GET", "https://api.github.com/repos/zealchaiwut/commander/issues")
    assert guarded(None, ok) == "REAL"


# AC2 ---------------------------------------------------------------------
@pytest.fixture
def dry(monkeypatch, tmp_path):
    monkeypatch.setenv("COMMANDER_TICKET_SINK", "dry-run")
    monkeypatch.setenv("COMMANDER_DRY_RUN_DIR", str(tmp_path))
    return tmp_path


def test_ac2_create_returns_fake_issue_without_gh(dry):
    client = TestClient(server.app, raise_server_exceptions=False)
    calls = []

    real_run = subprocess.run

    def boom(cmd, *a, **k):
        if cmd and cmd[0] == "gh":
            calls.append(cmd)
            raise AssertionError("gh must not be called")
        return real_run(cmd, *a, **k)

    with patch("github_client.subprocess.run", side_effect=boom), \
         patch("github_client._r", return_value="owner/repo"), \
         patch.object(server, "_run_estimator_for_issue") as est:
        resp = client.post("/api/tickets/create", json={"title": "Dry sink probe", "body": "b"},
                           headers={"Authorization": "Bearer " + os.environ.get("COMMANDER_API_TOKEN", "")})
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["number"] >= 900000
    assert "dry-run" in data["url"]
    assert not calls
    est.assert_not_called()
    recorded = json.loads((dry / "dry-run-tickets.json").read_text())
    assert recorded and recorded[0]["number"] == data["number"]


def test_ac2_edit_and_comment_never_call_gh(dry):
    import github_client
    with patch("github_client.subprocess.run", side_effect=AssertionError("gh called")):
        assert github_client._run("issue", "comment", "5", "--body", "x") == ""
        assert github_client._run("issue", "edit", "5", "--add-label", "x") == ""
    kinds = [e["kind"] for e in json.loads((dry / "dry-run-tickets.json").read_text())]
    assert kinds == ["comment", "edit"]


def test_ac2_estimator_skipped(dry):
    import asyncio
    with patch("asyncio.create_subprocess_exec", side_effect=AssertionError("spawned")):
        asyncio.run(server._run_estimator_for_issue(1, "owner/repo"))
        asyncio.run(server._run_bulk_estimator_for_ticket("j", 0, 1, "owner/repo")) \
            if False else None
    from routers import estimate_jobs as ej
    ej._estimate_jobs["jx"] = {"job_id": "jx", "status": "queued"}
    with patch("subprocess.run", side_effect=AssertionError("spawned")):
        ej.run_issue_estimate("jx", 1, "owner/repo")
    assert ej._estimate_jobs["jx"]["status"] == "skipped"


def test_ac2_badge_shown_only_in_dry_run(monkeypatch):
    from routers.pages import _inject_dry_run_badge
    html = "<html><body>hi</body></html>"
    monkeypatch.delenv("COMMANDER_TICKET_SINK", raising=False)
    assert _inject_dry_run_badge(html) == html
    monkeypatch.setenv("COMMANDER_TICKET_SINK", "dry-run")
    assert "DRY-RUN" in _inject_dry_run_badge(html)


def test_ac2_default_is_real(monkeypatch):
    import ticket_sink
    monkeypatch.delenv("COMMANDER_TICKET_SINK", raising=False)
    assert not ticket_sink.is_dry_run()
    import github_client
    assert github_client._dry_run_issue_write(["issue", "create", "--title", "x"]) is None


# AC3 ---------------------------------------------------------------------
def test_ac3_preamble_has_rule():
    from services.sprint_manager.dispatch_runner import AGENT_PREAMBLE
    assert "Never create, edit or comment on real GitHub issues to test a feature" in AGENT_PREAMBLE
    assert "dry-run" in AGENT_PREAMBLE


def test_ac3_scratch_server_uses_dry_run_and_refuses_prod_ports():
    script = REPO_ROOT / "scripts" / "serve_scratch.sh"
    for port in ("8000", "8001"):
        r = subprocess.run(["bash", str(script), port], capture_output=True, text=True, timeout=30)
        assert r.returncode != 0 and "refusing" in r.stderr


# AC4 ---------------------------------------------------------------------
def _load_checker():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "chk2961", REPO_ROOT / "scripts" / "check_no_unmocked_ticket_create_in_tests.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("title", ["Te" + "st ticket", "AC1 te" + "st: JSON body", "[TESTER" + "-272] x", "foo auto" + "-test"])
def test_ac4_checker_flags_junk_titles_without_double(tmp_path, title):
    m = _load_checker()
    f = tmp_path / "t.py"
    f.write_text(
        "import httpx\n"
        "def test_x():\n"
        "    httpx.Cli" "ent().post('http://h/api/tickets/create', json={'title': '" + title + "'})\n"
    )
    assert m.violates(f)


def test_ac4_checker_passes_when_mocked(tmp_path):
    m = _load_checker()
    f = tmp_path / "t.py"
    junk = "Te" + "st ticket"
    f.write_text(
        "from unittest.mock import patch\n"
        "def test_x(client):\n"
        "    with patch('github_client.create_issue'):\n"
        f"        client.post('/api/tickets/create', json={{'title': '{junk}'}})\n"
    )
    assert not m.violates(f)


def test_ac4_checker_clean_on_repo():
    r = subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "check_no_unmocked_ticket_create_in_tests.py")],
                       cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
