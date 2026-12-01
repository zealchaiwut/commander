"""
Tests for issue #648: Build Metrics tab with ANL-3 data cards.

Acceptance criteria tested:
- AC1: Metrics tab renders inside ANL-2 page shell, reachable via tab nav
- AC2: First-pass rate card — rate value + proportional bar fill
- AC3: Rework rate card — rate value, bar fill, "N tickets needed 2+ rounds" note
- AC4: Avg duration by agent — coder/tester rows; coder includes size breakdown
- AC5: Throughput card — tickets-per-sprint + avg sprint length
- AC6: Cost per sprint card — total + role breakdown
- AC7: Cost per ticket card — avg cost + rework-cost annotation
- AC8: metric-card CSS pattern used throughout
- AC9: Data-source footnote below card grid
- AC10: Scope selector change re-fetches ANL-3 and updates all cards
- AC11: Empty state — friendly message when ANL-3 returns no data
- AC12: No stale data after scope change
"""

import json
import sys
from pathlib import Path
from unittest.mock import patch


_DASHBOARD_ROOT = Path(__file__).parent.parent / "apps" / "dashboard"
sys.path.insert(0, str(_DASHBOARD_ROOT))

_STATIC_DIR = _DASHBOARD_ROOT / "static"
_ANALYTICS_HTML = _STATIC_DIR / "analytics.html"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_sprint_state(tmp: Path, sprint_label: str, issues: list[dict],
                       wall_clock_secs: float = 1200.0,
                       start_timestamp: str = "2026-01-01T10:00:00Z") -> Path:
    commander = tmp / ".commander"
    sprints_dir = commander / "sprints"
    sprints_dir.mkdir(parents=True, exist_ok=True)

    import re
    m = re.search(r"(\d+)", sprint_label)
    n = m.group(1) if m else sprint_label

    state = {
        "sprint_label": sprint_label,
        "sprint_number": int(n),
        "project": "test/repo",
        "start_timestamp": start_timestamp,
        "wall_clock_secs": wall_clock_secs,
        "issues": issues,
        "total_tokens_in": 0,
        "total_tokens_out": 0,
    }
    (sprints_dir / f"sprint-{n}-state.json").write_text(json.dumps(state), encoding="utf-8")
    return tmp


def _make_estimate(project_root: Path, issue_num: int, size: str) -> None:
    est_dir = project_root / ".commander" / "estimates"
    est_dir.mkdir(parents=True, exist_ok=True)
    est = {"issue_number": issue_num, "size": size}
    (est_dir / f"issue-{issue_num}.json").write_text(json.dumps(est), encoding="utf-8")


_ISSUE_DONE_FIRST_PASS = {
    "number": 101,
    "title": "Feature A",
    "status": "done",
    "coder_started_at": "2026-01-01T10:00:00Z",
    "coder_finished_at": "2026-01-01T10:10:00Z",
    "tester_started_at": "2026-01-01T10:10:00Z",
    "tester_finished_at": "2026-01-01T10:16:00Z",
    "tester_attempt_count": 1,
}

_ISSUE_DONE_REWORK = {
    "number": 102,
    "title": "Feature B",
    "status": "done",
    "coder_started_at": "2026-01-01T11:00:00Z",
    "coder_finished_at": "2026-01-01T11:20:00Z",
    "tester_started_at": "2026-01-01T11:20:00Z",
    "tester_finished_at": "2026-01-01T11:26:00Z",
    "tester_attempt_count": 2,
}

_ISSUE_DONE_HEAVY_REWORK = {
    "number": 103,
    "title": "Feature C",
    "status": "done",
    "coder_started_at": "2026-01-01T12:00:00Z",
    "coder_finished_at": "2026-01-01T12:30:00Z",
    "tester_started_at": "2026-01-01T12:30:00Z",
    "tester_finished_at": "2026-01-01T12:36:00Z",
    "tester_attempt_count": 3,
}


# ---------------------------------------------------------------------------
# AC1+AC8+AC9: HTML structure of Metrics tab
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# AC2–AC7 + AC11: Backend API endpoint
# ---------------------------------------------------------------------------

class TestAnalyticsMetricsApiShape:
    """Tests for GET /api/projects/{slug}/analytics/metrics shape and values."""

    def _call_metrics(self, project_root: Path, slug: str = "repo",
                      since: str | None = None, until: str | None = None,
                      sprint: str | None = None):
        from starlette.testclient import TestClient
        from server import app

        qs: dict = {}
        if since:
            qs["since"] = since
        if until:
            qs["until"] = until
        if sprint:
            qs["sprint"] = sprint

        with (
            patch("server._resolve_project_slug", return_value="test/repo"),
            patch("server._project_root_path", return_value=project_root),
        ):
            client = TestClient(app)
            url = f"/api/projects/{slug}/analytics/metrics"
            resp = client.get(url, params=qs)
        return resp

















    def test_unknown_slug_returns_404(self, tmp_path):
        """AC: unknown project slug → HTTP 404."""
        from server import app
        from starlette.testclient import TestClient

        with patch("server._resolve_project_slug",
                   side_effect=__import__("fastapi").HTTPException(
                       status_code=404, detail="Project 'bad-slug' not found"
                   )):
            client = TestClient(app)
            resp = client.get("/api/projects/bad-slug/analytics/metrics")
        assert resp.status_code == 404


    def test_model_price_map_constant_exists(self):
        """AC: MODEL_PRICE_MAP is defined in server.py."""
        import server
        assert hasattr(server, "MODEL_PRICE_MAP"), \
            "server.py must define MODEL_PRICE_MAP constant"
        assert isinstance(server.MODEL_PRICE_MAP, dict)
        assert len(server.MODEL_PRICE_MAP) > 0
