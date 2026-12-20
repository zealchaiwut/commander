"""AC tests for #2967 — keyset-paged sprint history, separate counts, lazy History."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_f3_history_paging__2906 import env, _ins, svc  # noqa: F401,E402

REPO = Path(__file__).resolve().parent.parent


def _all_pages(client, limit=20):
    pages, cursor = [], ""
    for _ in range(50):
        r = client.get("/api/sprints/history", params={"limit": limit, "cursor": cursor})
        assert r.status_code == 200
        body = r.json()
        pages.append(body)
        cursor = body.get("next_cursor")
        if not cursor:
            break
    return pages


def test_ac1_page_size_limit(env):
    client, db = env
    for i in range(1, 46):
        _ins(db, f"sprint-{i}", "completed", i)
    body = client.get("/api/sprints/history", params={"limit": 20, "cursor": ""}).json()
    assert len(body["sprints"]) <= 20


def test_ac1_ordered_by_started_at_desc(env):
    client, db = env
    # label order deliberately disagrees with time order
    for label, day in [("sprint-1", 50), ("sprint-2", 10), ("sprint-3", 30)]:
        _ins(db, label, "completed", day)
    body = client.get("/api/sprints/history", params={"limit": 20}).json()
    assert [s["label"] for s in body["sprints"]] == ["sprint-1", "sprint-3", "sprint-2"]


def test_ac2_cursor_continuity_no_dupes_or_skips(env):
    client, db = env
    for i in range(1, 46):
        _ins(db, f"sprint-{i}", "completed", i)
    labels = [s["label"] for p in _all_pages(client) for s in p["sprints"]]
    assert len(labels) == len(set(labels)) == 45


def test_ac2_tiebreak_equal_started_at(env):
    client, db = env
    for i in range(1, 31):
        _ins(db, f"sprint-{i}", "completed", 7)  # identical timestamps
    pages = _all_pages(client, limit=10)
    labels = [s["label"] for p in pages for s in p["sprints"]]
    assert len(labels) == len(set(labels)) == 30
    assert all(len(p["sprints"]) <= 10 for p in pages)


def test_ac3_last_page_null_cursor(env):
    client, db = env
    for i in range(1, 6):
        _ins(db, f"sprint-{i}", "completed", i)
    body = client.get("/api/sprints/history", params={"limit": 20, "cursor": ""}).json()
    assert body["next_cursor"] is None


def test_ac5_counts_endpoint_and_list_has_no_counts(env):
    client, db = env
    for i in range(1, 6):
        _ins(db, f"sprint-{i}", "completed", i)
    counts = client.get("/api/sprints/history/counts").json()
    assert counts["all"] == 5
    body = client.get("/api/sprints/history", params={"limit": 20}).json()
    assert "history_total" not in body and "needs_attention_count" not in body


def test_ac1_does_not_load_all_rows_and_slice(env, monkeypatch):
    """Keyset paging must not materialise every record to serve one page."""
    client, db = env
    for i in range(1, 46):
        _ins(db, f"sprint-{i}", "completed", i)
    seen = {}
    real = svc._collect_records

    def spy(*a, **k):
        r = real(*a, **k)
        seen["n"] = len(r[0])
        return r

    monkeypatch.setattr(svc, "_collect_records", spy)
    client.get("/api/sprints/history", params={"limit": 20, "cursor": ""})
    assert seen.get("n", 0) <= 20, f"loaded {seen.get('n')} records for a 20-row page"


def test_ac6_dashboard_no_history_requests_before_tab_opens():
    r = subprocess.run(
        ["node", "--test", str(REPO / "tests/frontend/history-lazy-2967.test.mjs")],
        capture_output=True, text=True, cwd=REPO)
    assert r.returncode == 0, r.stdout + r.stderr
