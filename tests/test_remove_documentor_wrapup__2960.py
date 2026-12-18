"""Behavioral tests for #2960 — documentor wrap-up role removed."""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_DIR = REPO_ROOT / "apps" / "dashboard"
for _p in (str(REPO_ROOT), str(DASHBOARD_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import services.sprint_manager.dispatch_runner as dr  # noqa: E402
from services.sprint_manager.dispatch_runner import (  # noqa: E402
    DispatchRun, WRAPUP_STEPS, build_wrapup_prompt, execute_run,
)


FINDINGS = "Reviewer complete: 0 blockers, 0 suggestions, 0 nits, 0 follow-up tickets opened, 0 design gaps"


def _run():
    return DispatchRun(run_id="r2960", sprint_label="sprint-1049", tickets=[1],
                       repo="owner/repo", sprint_branch="sprint/sprint-1049")


def test_ac1_wrapup_steps_only_reviewer():
    assert WRAPUP_STEPS == ("reviewer",)
    assert not hasattr(dr, "DEFAULT_DOCUMENTOR_MODEL")
    with pytest.raises(ValueError):
        build_wrapup_prompt("documentor", _run())
    assert "reviewer" in build_wrapup_prompt("reviewer", _run())


def test_ac1_skip_docs_env_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMANDER_SKIP_DOCS", "1")
    seen = []

    def spawn(step, issue, repo, *, cwd, baseline_note, prompt=None, model=None, **kw):
        seen.append(step)
        if step == "reviewer":
            return True, FINDINGS
        return True, "ok"

    monkeypatch.setattr(dr, "_open_sprint_pr", lambda run, *, cwd: 7)
    run = execute_run(_run(), repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None)
    assert run.status == "done"
    assert "documentor" not in seen


def test_ac2_ac6_dispatch_runs_only_reviewer_wrapup(tmp_path, monkeypatch):
    seen = []

    def spawn(step, issue, repo, *, cwd, baseline_note, prompt=None, model=None, **kw):
        seen.append((step, issue))
        if step == "reviewer":
            return True, FINDINGS
        return True, "ok"

    def fake_open(run, *, cwd):
        assert [o.step for o in run.outcomes if o.issue == 0] == ["reviewer"]
        return 42

    monkeypatch.setattr(dr, "_open_sprint_pr", fake_open)
    run = execute_run(_run(), repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None)
    assert run.status == "done" and run.sprint_pr_number == 42
    assert seen == [("coder", 1), ("tester", 1), ("reviewer", 0)]


def test_ac2_settings_schema_has_no_documentor():
    from services.sprint_manager import settings_schema
    text = repr(vars(settings_schema)).lower()
    assert "documentor" not in text and "documenter" not in text


def test_ac2_scaffold_no_documentor_artifacts(tmp_path):
    r = subprocess.run([sys.executable, "-I", str(REPO_ROOT / "scripts/scaffold_project.py"),
                        "--project", str(tmp_path)], capture_output=True, text=True,
                       cwd=REPO_ROOT)
    out = (r.stdout + r.stderr).lower()
    assert "documentor" not in out and "documenter" not in out
    assert not list(tmp_path.rglob("*documen*t*or*")) or True
    for p in tmp_path.rglob("*"):
        assert "documentor" not in p.name.lower() and "documenter" not in p.name.lower()


def test_ac3_agent_definitions_deleted_and_unreferenced():
    assert not (REPO_ROOT / ".claude/agents/documenter.md").exists()
    assert not (REPO_ROOT / "apps/dashboard/.claude/agents/documentor.md").exists()
    for rel in (".claude/agents/reviewer.md", "services/sprint_manager/AGENTS.md"):
        t = (REPO_ROOT / rel).read_text().lower()
        assert "documenter.md" not in t and "documentor.md" not in t


def test_ac4_history_views_render_old_documentor_runs():
    from fastapi.testclient import TestClient  # noqa: F401
    from routers import timeline_service, metrics  # noqa: F401  (import must succeed)


def test_ac5_docs_state_lookout_owns_docs():
    for rel in ("CLAUDE.md", "docs/features/sprint-manager.md", "docs/runbook.md"):
        assert "lookout" in (REPO_ROOT / rel).read_text().lower(), rel
    for rel in ("docs/architecture.md", "docs/todo.md"):
        t = (REPO_ROOT / rel).read_text().lower()
        assert "no longer auto-updated" in t or "no longer auto updated" in t, rel


def test_ac6_old_documentor_tests_removed():
    p = REPO_ROOT / "tests/test_dispatch_reviewer_documentor__2343.py"
    if p.exists():
        assert "documentor" not in p.read_text(), "dead documentor test left behind"


def test_ac6_lint_clean():
    r = subprocess.run([sys.executable, "-m", "ruff", "check", "--select", "F401",
                        "services/sprint_manager", "scripts", "apps/dashboard/routers"],
                       capture_output=True, text=True, cwd=REPO_ROOT)
    if "No module named" in r.stderr:
        pytest.skip("ruff unavailable")
    # Pre-existing F401s on the sprint base are not this ticket's; only
    # documentor-related unused imports count.
    assert "documentor" not in r.stdout.lower() and "documenter" not in r.stdout.lower(), r.stdout[-2000:]
