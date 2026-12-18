"""Issue #2853: overview._project_rows must not crash on dotted sprint labels."""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))

from routers import overview  # noqa: E402


def test_sort_key_handles_dotted_and_odd_labels():
    labels = ["sprint-10", "sprint-1024.1", "sprint-2", "sprint-1024", "weird"]
    assert sorted(labels, key=overview._sprint_sort_key) == [
        "sprint-2", "sprint-10", "sprint-1024", "sprint-1024.1", "weird"]


def test_project_rows_with_dotted_lifecycle_label(monkeypatch):
    import db, github_client as gc
    issue = {"number": 5, "title": "t", "state": "open", "body": "## Acceptance Criteria\n- [ ] x",
             "labels": [{"name": "sprint-1024.1"}, {"name": "sprint-3"}]}
    monkeypatch.setattr(gc, "cached_open_issues_with_body", lambda repo: [issue])
    monkeypatch.setattr(gc, "list_all_open_issues", lambda repo_name=None: [issue])
    monkeypatch.setattr(gc, "list_issues", lambda *a, **k: [])
    monkeypatch.setattr(db, "list_sprints_lifecycle", lambda: [
        {"label": "sprint-1024.1", "project": "o/alpha", "state": "running"}])
    overview._project_rows({"repo": "o/alpha"})  # must not raise ValueError
