"""Issue #2843: single readiness object. No live HTTP."""
from __future__ import annotations
import subprocess, sys
from pathlib import Path
import pytest

_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))
sys.path.insert(0, str(_ROOT / "tests"))

from services.sprint_manager.readiness import compute_readiness  # noqa: E402
from test_add_overview_landing_page_with_cross_pro__2494 import env, issue, get  # noqa: E402,F401


def _fixture():
    # 13 tickets without AC, sized so total = 4.5h > 3h budget (9 x 30m)
    return [{"number": n, "has_ac": False, "size": "size-L"} for n in range(1, 10)] + \
           [{"number": n, "has_ac": False, "size": None} for n in range(10, 14)]


def test_plan_readiness__ac1_not_ready_names_both_reasons():
    rd = compute_readiness(_fixture(), 180)
    assert rd["ready"] is False
    assert any("13 tickets missing AC" in f for f in rd["failing"])
    assert any(f.startswith("Over budget") for f in rd["failing"])
    assert rd["estimate_hours"] == 4.5 and rd["budget_hours"] == 3.0


def test_plan_readiness__ac3_estimate_vs_budget_in_object():
    rd = compute_readiness([{"number": 1, "has_ac": True, "size": "size-S"}], 180)
    assert rd["ready"] is True
    assert rd["budget_hours"] == 3.0 and rd["estimate_hours"] > 0


def test_plan_readiness__ac4_failing_checks_have_actions():
    rd = compute_readiness(_fixture(), 180)
    acts = {c["key"]: c["action"] for c in rd["checks"] if not c["ok"]}
    assert acts["missing-ac"]["label"] == "Draft AC with BA"
    assert acts["unestimated"]["label"] == "Estimate unsized"
    assert acts["budget"]["label"] == "Move tickets"
    assert all(c["action"] is None for c in rd["checks"] if c["ok"])


def test_plan_readiness__ac5_overview_row_same_check_names(env):
    st, c = env
    tickets = [issue(n, "sprint-9", "size-L", body="no criteria") for n in range(1, 10)]
    st["issues"] = {"o/alpha": tickets, "o/beta": []}
    r = get(c)["rows"][0]
    assert r["kind"] == "not_ready"
    rd = r["readiness"]
    assert rd["ready"] is False
    assert any("9 tickets missing AC" in f for f in rd["failing"])
    assert any(f.startswith("Over budget") for f in rd["failing"])
    for name in rd["failing"]:
        assert name in r["reason"]


def test_plan_readiness__frontend_node_suite():
    t = _ROOT / "tests" / "frontend" / "plan-readiness-2843.test.mjs"
    p = subprocess.run(["node", "--test", str(t)], capture_output=True, text=True, cwd=_ROOT)
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-1000:]
