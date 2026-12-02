"""Cross-project dispatch fixes (2026-12-02, viral-radar sprint-17 / lookout sprint-16).

1. A coder saying "I did not merge it" is following the workflow, not asking
   for rework — it must not fail the step.
2. With a sprint branch active, coder/tester prompts carry the branch rules, so
   projects without commander's start/finish_feature scripts integrate on
   sprint/sprint-N instead of develop.
3. The sprint-PR gate runs a project's suite with the project's interpreter.
"""
from __future__ import annotations

import stat
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.sprint_manager import dispatch_runner as dr  # noqa: E402
from services.sprint_manager.dispatch_runner import (  # noqa: E402
    DispatchRun,
    ProjectDispatchConfig,
    execute_run,
    load_project_config,
    resolve_test_python,
    sprint_branch_instructions,
)
from services.sprint_manager.pytest_runner import run_pytest  # noqa: E402
from services.sprint_manager.ticket_verify import (  # noqa: E402
    report_recommends_rework,
    verify_step,
)

CODER_REPORT = (
    "Issue #198 is implemented on `feature/198-x`, pushed, labelled SIT, and "
    "commented. I did not merge it."
)


# ── 1. verifier ─────────────────────────────────────────────────────────────

def test_coder_did_not_merge_is_not_rework():
    assert report_recommends_rework(CODER_REPORT, step="coder") == (False, "")


def test_tester_did_not_merge_is_still_rework():
    assert report_recommends_rework(CODER_REPORT, step="tester")[0] is True


def test_coder_explicit_rework_recommendation_still_caught():
    text = "Tests fail on AC2; I recommend rework before this goes further."
    assert report_recommends_rework(text, step="coder")[0] is True


def test_verify_step_passes_coder_at_sit_saying_did_not_merge():
    ok, why = verify_step(
        step="coder", issue=198, repo="o/r", report=CODER_REPORT,
        fetch_labels=lambda n, r: ["SIT", "sprint-17"],
    )
    assert ok, why


def test_verify_step_fails_tester_declining_to_merge():
    ok, why = verify_step(
        step="tester", issue=198, repo="o/r",
        report="AC3 fails. I declined to merge.",
        fetch_labels=lambda n, r: ["SIT"],
    )
    assert not ok and "rework" in why


# ── 2. sprint-branch prompt rules ────────────────────────────────────────────

def _config(tmp_path: Path, **kw) -> ProjectDispatchConfig:
    (tmp_path / "coder").mkdir(exist_ok=True)
    (tmp_path / "tester").mkdir(exist_ok=True)
    return ProjectDispatchConfig(
        repo_name="o/r",
        coder_prompt="CODE {issue_url}",
        tester_prompt="TEST {issue_url}",
        coder_worktree=tmp_path / "coder",
        tester_worktree=tmp_path / "tester",
        **kw,
    )


def _run(sprint_branch):
    return DispatchRun(
        run_id="rxp", sprint_label="sprint-17", tickets=[1], repo="o/r",
        sprint_branch=sprint_branch,
    )


def _capture(tmp_path, monkeypatch, sprint_branch):
    prompts: dict[str, str] = {}

    def spawn(step, issue, repo, *, cwd, baseline_note, prompt=None, model=None, **kw):
        prompts[step] = prompt or ""
        return True, "ok"

    monkeypatch.setenv("COMMANDER_SKIP_REVIEW", "1")
    monkeypatch.setenv("COMMANDER_SKIP_DOCS", "1")
    monkeypatch.setattr(dr, "_open_sprint_pr", lambda run, *, cwd, **kw: None)
    run = execute_run(
        _run(sprint_branch), repo_root=tmp_path, cwd=tmp_path, spawn=spawn,
        config=_config(tmp_path), verify=None,
    )
    assert run.status == "done"
    return prompts


def test_prompts_carry_sprint_branch_rules(tmp_path, monkeypatch):
    prompts = _capture(tmp_path, monkeypatch, "sprint/sprint-17")
    assert prompts["coder"].startswith("CODE https://github.com/o/r/issues/1")
    assert "origin/sprint/sprint-17" in prompts["coder"]
    assert "git merge --no-ff" in prompts["tester"]
    assert "push origin sprint/sprint-17" in prompts["tester"]
    assert "never into develop" in prompts["tester"]


def test_no_sprint_branch_leaves_prompts_untouched(tmp_path, monkeypatch):
    prompts = _capture(tmp_path, monkeypatch, None)
    assert prompts["coder"] == "CODE https://github.com/o/r/issues/1"
    assert prompts["tester"] == "TEST https://github.com/o/r/issues/1"


def test_wrapup_steps_get_no_branch_rules():
    assert sprint_branch_instructions("reviewer", "sprint/sprint-1") == ""
    assert sprint_branch_instructions("documentor", "sprint/sprint-1") == ""


# ── 3. project interpreter for the sprint-PR gate ───────────────────────────

def test_resolve_test_python_prefers_sprint_yaml(tmp_path):
    cfg = _config(tmp_path, test_python="/opt/py/bin/python")
    assert resolve_test_python(cfg) == "/opt/py/bin/python"


def test_resolve_test_python_finds_coder_venv(tmp_path):
    cfg = _config(tmp_path)
    venv_py = tmp_path / "coder" / ".venv" / "bin" / "python"
    venv_py.parent.mkdir(parents=True)
    venv_py.write_text("")
    assert resolve_test_python(cfg) == str(venv_py)


def test_resolve_test_python_none_without_venv(tmp_path):
    assert resolve_test_python(_config(tmp_path)) is None
    assert resolve_test_python(None) is None


def test_load_project_config_reads_tests_python(tmp_path):
    (tmp_path / ".commander").mkdir()
    (tmp_path / ".commander" / "sprint.yaml").write_text(
        "repo_name: o/r\n"
        "agents: {coder_prompt_template: c, tester_prompt_template: t}\n"
        f"worktrees: {{coder: {tmp_path}, tester: {tmp_path}}}\n"
        "tests: {python: /x/bin/python}\n"
    )
    (tmp_path / "coder").mkdir()
    # Discovery walks up from the clone, as dispatch's cwd is the coder clone.
    assert load_project_config(tmp_path / "coder").test_python == "/x/bin/python"


def test_run_pytest_uses_given_interpreter(tmp_path):
    fake = tmp_path / "fakepy"
    fake.write_text('#!/bin/sh\necho "FAKEPY $@"\n')
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    proc = run_pytest(["tests/", "-q"], cwd=tmp_path, timeout=30, python=str(fake))
    assert proc.stdout.strip() == "FAKEPY -m pytest tests/ -q"


def test_gate_passes_interpreter_to_run_pytest(tmp_path, monkeypatch):
    """_open_sprint_pr hands the resolved interpreter to the gate."""
    seen = {}

    def fake_gate(**kw):
        seen.update(kw)
        return False, "stop here"

    monkeypatch.setattr(dr, "_gate_sprint_pr", fake_gate)
    run = _run("sprint/sprint-17")
    assert dr._open_sprint_pr(run, cwd=tmp_path, python="/p/bin/python") is None
    assert seen["python"] == "/p/bin/python"
    assert "baseline gate refused" in (run.sprint_pr_error or "")
