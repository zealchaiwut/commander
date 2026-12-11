"""Tests for #2835: History service speed + paging (in-process, no live HTTP)."""
from __future__ import annotations

import time

import pytest

from test_ux_a1_history_api_order__2834 import _load_svc, _db, P  # noqa: F401
import db


def _seed(svc, tmp_path, n=150):
    d = tmp_path / "sprints"
    d.mkdir(exist_ok=True)
    for i in range(1, n + 1):
        db.record_sprint_start(f"sprint-{i}", project=P)
    return d


def test_ac1_warm_limit20_under_1_5s_with_150_sprints(tmp_path, monkeypatch):
    svc = _load_svc()
    d = _seed(svc, tmp_path)
    import github_client
    calls = []
    def fake(repo_name=None, **kw):
        calls.append(repo_name)
        return []
    monkeypatch.setattr(github_client, "list_summary_issues", fake, raising=False)
    svc._summary_cache.clear()
    svc.get_sprint_history(sprints_dir=d, project=P, limit=20)  # cold
    t = time.perf_counter()
    res = svc.get_sprint_history(sprints_dir=d, project=P, limit=20)
    elapsed = time.perf_counter() - t
    assert res["total"] == 150 and len(res["sprints"]) == 20
    assert elapsed < 1.5, elapsed


def test_ac1b_github_summary_memoised(monkeypatch):
    svc = _load_svc()
    calls = []
    monkeypatch.setattr(svc, "_github_summary_by_label_uncached",
                        lambda p: calls.append(p) or {"x": {}})
    svc._summary_cache.clear()
    for _ in range(3):
        assert svc._github_summary_by_label("o/r") == {"x": {}}
    assert calls == ["o/r"]


def test_ac2_pages_have_no_duplicates(tmp_path):
    svc = _load_svc()
    d = _seed(svc, tmp_path, 60)
    p1 = svc.get_sprint_history(sprints_dir=d, project=P, limit=20, offset=0)
    p2 = svc.get_sprint_history(sprints_dir=d, project=P, limit=20, offset=20)
    l1 = [r["label"] for r in p1["sprints"]]
    l2 = [r["label"] for r in p2["sprints"]]
    assert len(l1) == len(l2) == 20 and not set(l1) & set(l2)
    assert l1[0] == "sprint-60" and l2[0] == "sprint-40"


def test_ac3_total_is_real_total_not_page_size(tmp_path):
    svc = _load_svc()
    d = _seed(svc, tmp_path, 60)
    res = svc.get_sprint_history(sprints_dir=d, project=P, limit=20)
    assert res["total"] == 60 and len(res["sprints"]) == 20
