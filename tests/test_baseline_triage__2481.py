"""Verification for #2481 — baseline triage follow-up."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINT = ROOT / "scripts" / "check_no_source_text_asserts_in_tests.py"


def _lint(d):
    return subprocess.run([sys.executable, str(LINT), str(d)], capture_output=True, text=True)


def test_known_failing_list_is_empty():
    lines = [l.strip() for l in (ROOT / "tests/frontend/.known-failing").read_text().splitlines()]
    assert [l for l in lines if l and not l.startswith("#")] == []


def test_dead_frontend_tests_removed():
    for n in ["activity-grouping","home-refresh", "home-triage",
              "logs-error-badge", "logs-tab-init-no-refererr-1991", "logs-view-controls", "sse-parser"]:
        assert not (ROOT / "tests/frontend" / f"{n}.test.mjs").exists()


def test_route_table_has_no_duplicates_and_no_hardcoded_count():
    sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
    import server
    from route_utils import flat_routes
    seen = set()
    for r in flat_routes(server.app):
        for m in getattr(r, "methods", None) or ["WS"]:
            key = (m, r.path)
            assert key not in seen
            seen.add(key)
    assert seen


def test_lint_blocks_new_violation(tmp_path):
    (tmp_path / "test_bad__1.py").write_text(
        'from pathlib import Path\n\ndef test_x():\n    src = Path("a.py").read_text()\n    assert "x" in src\n')
    r = _lint(tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr


def test_lint_passes_clean_dir(tmp_path):
    (tmp_path / "test_ok__1.py").write_text("def test_x():\n    assert 1 + 1 == 2\n")
    assert _lint(tmp_path).returncode == 0


def test_lint_clean_on_real_tests():
    assert _lint(ROOT / "tests").returncode == 0


def test_ci_workflow_runs_lint_on_pr():
    import yaml
    wf = yaml.safe_load((ROOT / ".github/workflows/no-source-text-asserts.yml").read_text())
    on = wf.get("on") or wf.get(True)
    assert "pull_request" in on
    steps = [s.get("run", "") for j in wf["jobs"].values() for s in j["steps"]]
    assert any("check_no_source_text_asserts_in_tests.py" in s for s in steps)


def test_dragdrop_smoke_restored_and_not_known_failing():
    assert (ROOT / "tests/frontend/dragdrop.smoke.test.mjs").exists()
    assert "dragdrop" not in (ROOT / "tests/frontend/.known-failing").read_text()
