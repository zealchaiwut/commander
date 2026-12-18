"""Issue #2707 — affected tests per ticket, full suite per sprint. No live HTTP."""
import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from services.sprint_manager import affected_tests as at  # noqa: E402


def _touch(root, rel):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("")
    return rel


def _graph(path, edges):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE edges (kind TEXT, source_qualified TEXT, target_qualified TEXT)")
    con.executemany("INSERT INTO edges VALUES (?,?,?)", edges)
    con.commit()
    con.close()


def test_graph_match(tmp_path):
    _touch(tmp_path, "services/foo.py")
    _touch(tmp_path, "tests/test_unrelated_name.py")
    g = tmp_path / "g.db"
    _graph(g, [("TESTED_BY", "/old/clone/services/foo.py::f",
                "/old/clone/tests/test_unrelated_name.py::test_x")])
    sel = at.select_tests(["services/foo.py"], tmp_path, graph_db=g)
    assert sel.graph_tests == ["tests/test_unrelated_name.py"]
    assert sel.naming_tests == [] and not sel.affected_empty


def test_naming_fallback_when_graph_has_no_match(tmp_path):
    _touch(tmp_path, "services/foo.py")
    _touch(tmp_path, "tests/test_foo.py")
    _touch(tmp_path, "tests/test_foo__ac.py")
    g = tmp_path / "g.db"
    _graph(g, [])
    sel = at.select_tests(["services/foo.py"], tmp_path, graph_db=g)
    assert sel.graph_tests == []
    assert sel.naming_tests == ["tests/test_foo.py", "tests/test_foo__ac.py"]


def test_no_match_logs_empty_affected_set(tmp_path):
    _touch(tmp_path, "services/lonely.py")
    sel = at.select_tests(["services/lonely.py"], tmp_path, graph_db=tmp_path / "missing.db")
    assert sel.selected == [] and sel.affected_empty
    assert any("empty" in l.lower() for l in sel.log_lines())


def test_ac_only_runs_ac_tests_and_logs_empty(tmp_path):
    _touch(tmp_path, "tests/test_new__1.py")
    sel = at.select_tests(["tests/test_new__1.py", "README.md"], tmp_path,
                          graph_db=tmp_path / "missing.db")
    assert sel.ac_tests == ["tests/test_new__1.py"]
    assert sel.selected == ["tests/test_new__1.py"]
    assert sel.affected_empty
    assert any("empty" in l.lower() for l in sel.log_lines())


def test_selection_telemetry_roundtrip(tmp_path):
    sel = at.Selection(ac_tests=["tests/test_a.py"], naming_tests=["tests/test_b.py"])
    at.write_selection(at.selection_path(tmp_path, 7), 7, sel, 12.5)
    data = at.load_selection(tmp_path, 7)
    assert data["selected"] == ["tests/test_a.py", "tests/test_b.py"]
    assert data["tester_seconds"] == 12.5
    assert at.load_selection(tmp_path, 8) is None


def test_step_outcome_records_selected_tests_and_duration(tmp_path):
    from services.sprint_manager import dispatch_runner as dr
    at.write_selection(at.selection_path(tmp_path, 5), 5,
                       at.Selection(ac_tests=["tests/test_a.py"]), 3.0)
    assert dr._selected_tests("tester", 5, tmp_path) == ["tests/test_a.py"]
    assert dr._selected_tests("coder", 5, tmp_path) is None
    d = dr.StepOutcome(issue=5, step="tester", ok=True, duration_s=3.0,
                       selected_tests=["tests/test_a.py"]).to_dict()
    assert d["selected_tests"] == ["tests/test_a.py"] and d["duration_s"] == 3.0


def test_scoped_run_never_runs_full_suite(tmp_path):
    import finish_feature as ff
    captured = {}

    def fake_try(*cmd):
        if cmd[:3] == ("git", "worktree", "add"):
            wt = Path(cmd[4])
            _touch(wt, "services/foo.py")
            _touch(wt, "tests/test_foo.py")
        return True, ""

    class P:
        stdout, stderr = "1 passed", ""

    def fake_pytest(args, **kw):
        captured["args"] = list(args)
        return P()

    with patch.object(ff, "_try", fake_try), \
         patch("services.sprint_manager.pytest_runner.run_pytest", fake_pytest):
        out, timed_out, sel, secs = ff._run_scoped_tests_on_branch("b", ["services/foo.py"], 60)
    assert sel.naming_tests == ["tests/test_foo.py"]
    assert captured["args"][-1] == "tests/test_foo.py"
    assert "tests/" not in captured["args"]


def test_scoped_run_with_nothing_selected_skips_pytest(tmp_path):
    import finish_feature as ff

    def boom(*a, **k):
        raise AssertionError("pytest must not run")

    with patch.object(ff, "_try", lambda *c: (True, "")), \
         patch("services.sprint_manager.pytest_runner.run_pytest", boom):
        out, timed_out, sel, secs = ff._run_scoped_tests_on_branch("b", ["docs/x.md"], 60)
    assert sel.selected == []


def test_scoped_check_refuses_new_failure_and_allows_baseline_failure():
    import finish_feature as ff
    sel = at.Selection(ac_tests=["tests/test_a.py"])
    out = "FAILED tests/test_a.py::test_x - boom\n1 failed"
    with patch.object(ff, "_run_scoped_tests_on_branch", return_value=(out, False, sel, 1.0)), \
         patch.object(ff, "_post_comment"), patch("services.sprint_manager.affected_tests.write_selection"):
        with pytest.raises(SystemExit):
            ff._scoped_check_or_exit(1, "b", ["x.py"], None, 60, "o/r", False)

        class B:
            failed_test_ids = ["tests/test_a.py::test_x"]
            errored_test_ids = []
        ff._scoped_check_or_exit(1, "b", ["x.py"], B(), 60, "o/r", False)


def test_wrapup_gate_failure_blocks_sprint_completion():
    from services.sprint_manager import dispatch_runner as dr
    run = dr.DispatchRun.__new__(dr.DispatchRun)
    run.sprint_branch, run.repo, run.sprint_label = "sprint/sprint-1", "o/r", "sprint-1"
    run.sprint_pr_error = None
    with patch.object(dr, "_gate_sprint_pr",
                      return_value=(False, "new failures: tests/test_z.py::test_z")):
        pr = dr._open_sprint_pr(run, cwd=Path("."))
    assert pr is None
    assert run.sprint_pr_error.startswith("baseline gate refused")
    assert "tests/test_z.py::test_z" in run.sprint_pr_error
