"""Behavioral tests for the P0 production-readiness fixes."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
sys.path.insert(0, str(ROOT / "scripts"))

from services.sprint_manager import dispatch_runner as dr  # noqa: E402
from services.sprint_manager import overnight_runner as orun  # noqa: E402
from services.sprint_manager import sprint_branch as sb  # noqa: E402


def _run(tmp_path, **kw):
    return dr.DispatchRun(run_id="r1", sprint_label="sprint-1", tickets=[1], repo="o/r", **kw)


# 1. shlex ---------------------------------------------------------------
def test_gate_sprint_pr_passes_quoted_marker_args_intact(tmp_path, monkeypatch):
    captured = {}
    base = SimpleNamespace(pytest_args='tests/ -q -m "not live_http" --timeout=120')
    import services.sprint_manager.commander_paths as cp
    import services.sprint_manager.merge_baseline as mb
    monkeypatch.delenv("COMMANDER_BASELINE_CHECK", raising=False)
    monkeypatch.setattr(cp, "discover_commander_dir", lambda cwd: tmp_path)
    monkeypatch.setattr(mb, "load_baseline", lambda repo, d: base)

    import services.sprint_manager.pytest_runner as pr

    def fake(args, cwd, timeout):
        captured["args"] = list(args)
        raise RuntimeError("stop")

    monkeypatch.setattr(pr, "run_pytest", fake)
    real_run = dr.subprocess.run
    monkeypatch.setattr(
        dr.subprocess, "run",
        lambda cmd, **kw: SimpleNamespace(returncode=0, stdout="", stderr="") if cmd[0] == "git" else real_run(cmd, **kw),
    )
    ok, _ = dr._gate_sprint_pr(sprint_branch="sprint/sprint-1", target="develop", repo="o/r", cwd=tmp_path)
    assert not ok
    assert "not live_http" in captured["args"]
    assert '"not' not in captured["args"]


# 3. crash safety --------------------------------------------------------
def test_execute_run_marks_failed_on_unexpected_exception(tmp_path, monkeypatch):
    def boom(run, **kw):
        raise ValueError("kaboom")

    monkeypatch.setattr(dr, "_execute_run_inner", boom)
    run = _run(tmp_path)
    out = dr.execute_run(run, repo_root=tmp_path, cwd=tmp_path)
    assert out.status == "failed"
    assert "kaboom" in out.error
    assert json.loads(dr.run_path("r1", tmp_path).read_text())["status"] == "failed"


def test_startup_sweep_marks_stale_runs_interrupted(tmp_path):
    for rid, st in (("a", "running"), ("b", "queued"), ("c", "done")):
        r = dr.DispatchRun(run_id=rid, sprint_label="s", tickets=[], status=st)
        dr.save_run(r, tmp_path)
    assert dr.mark_stale_runs_interrupted(tmp_path) == 2
    status = {rid: json.loads(dr.run_path(rid, tmp_path).read_text())["status"] for rid in "abc"}
    assert status == {"a": "interrupted", "b": "interrupted", "c": "done"}


# 2. overnight -----------------------------------------------------------
def test_overnight_passes_sprint_branch_to_dispatch(tmp_path):
    seen = {}

    def fake_start(**kw):
        seen.update(kw)
        return dr.DispatchRun(run_id="d1", sprint_label="s", tickets=[1], status="done")

    orun.start_overnight(
        "sprint-1", [1], repo="o/r", repo_root=tmp_path, cwd=tmp_path,
        start_dispatch=fake_start, background=False, sprint_branch="sprint/sprint-1",
    )
    assert seen["sprint_branch"] == "sprint/sprint-1"


def test_overnight_wrapup_failure_is_not_reported_done(tmp_path):
    def fake_start(**kw):
        return dr.DispatchRun(
            run_id="d1", sprint_label="s", tickets=[1], status="failed",
            failed_step="reviewer", error="boom",
        )

    run = orun.start_overnight(
        "sprint-1", [1], repo="o/r", repo_root=tmp_path, cwd=tmp_path,
        start_dispatch=fake_start, background=False,
    )
    assert run.status == "exhausted"
    assert "reviewer" in run.detail


# 4. concurrent dispatch -------------------------------------------------
def test_refuse_if_dispatch_active_raises_409(tmp_path):
    from fastapi import HTTPException
    from routers.sprints import _refuse_if_dispatch_active

    dr.save_run(dr.DispatchRun(run_id="x", sprint_label="sprint-1", tickets=[1], repo="o/r", status="running"), tmp_path)
    with pytest.raises(HTTPException) as e:
        _refuse_if_dispatch_active(tmp_path, "sprint-1", "o/r")
    assert e.value.status_code == 409
    _refuse_if_dispatch_active(tmp_path, "sprint-2", "o/r")  # different sprint is fine


# 5. fail closed ---------------------------------------------------------
def test_strict_detect_raises_on_lookup_error(monkeypatch):
    fake = type("G", (), {})()
    fake.get_issue = lambda n, repo_name=None: {"labels": [{"name": "sprint-1"}]}
    fake.repo = lambda: "o/r"
    monkeypatch.setitem(sys.modules, "github_client", fake)
    monkeypatch.setattr(sb, "_try", lambda *a: (False, "HTTP 403: rate limit exceeded"))
    with pytest.raises(sb.SprintBranchLookupError):
        sb.detect_sprint_branch_for_issue(1, strict=True)
    assert sb.detect_sprint_branch_for_issue(1) is None  # lenient default unchanged


def test_strict_detect_returns_none_on_404(monkeypatch):
    fake = type("G", (), {})()
    fake.get_issue = lambda n, repo_name=None: {"labels": [{"name": "sprint-1"}]}
    fake.repo = lambda: "o/r"
    monkeypatch.setitem(sys.modules, "github_client", fake)
    monkeypatch.setattr(sb, "_try", lambda *a: (False, "gh: Branch not found (HTTP 404)"))
    assert sb.detect_sprint_branch_for_issue(1, strict=True) is None


# 6. auth ----------------------------------------------------------------
def _req(method="POST", host="1.2.3.4", headers=None):
    from starlette.requests import Request
    hdrs = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    return Request({"type": "http", "method": method, "headers": hdrs, "client": (host, 1), "path": "/x"})


def test_auth_require_token_blocks_writes_when_unset(monkeypatch):
    from routers.auth import bearer_auth_gate
    monkeypatch.delenv("COMMANDER_API_TOKEN", raising=False)
    monkeypatch.setenv("COMMANDER_REQUIRE_TOKEN", "1")
    assert bearer_auth_gate(_req("POST")).status_code == 503
    assert bearer_auth_gate(_req("GET")) is None


def test_auth_proxied_localhost_not_exempt(monkeypatch):
    from routers.auth import bearer_auth_gate
    monkeypatch.setenv("COMMANDER_API_TOKEN", "secret")
    assert bearer_auth_gate(_req(host="127.0.0.1")) is None
    assert bearer_auth_gate(_req(host="127.0.0.1", headers={"X-Forwarded-For": "9.9.9.9"})).status_code == 401
    ok = _req(host="127.0.0.1", headers={"X-Forwarded-For": "9.9.9.9", "Authorization": "Bearer secret"})
    assert bearer_auth_gate(ok) is None


def test_list_dispatch_runs_finds_run_in_commander_root(tmp_path, monkeypatch):
    """Run files written under the Commander root are visible to project-root readers."""
    commander = tmp_path / "commander"
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setattr(dr, "_COMMANDER_ROOT", commander)
    dr.save_run(dr.DispatchRun(run_id="cc", sprint_label="sprint-1", tickets=[1], repo="o/r", status="done"), commander)
    found = dr.list_dispatch_runs(project, statuses={"done"}, sprint_label="sprint-1", repo="o/r")
    assert [r["run_id"] for r in found] == ["cc"]
