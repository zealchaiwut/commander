"""#2838 AC5: /project/{slug}/logs?sprint= serves a log page, never History."""
import sys
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))
import server as srv  # noqa: E402


def test_logs_page__sprint_returns_log_page_not_history(tmp_path):
    (tmp_path / ".commander" / "sprints").mkdir(parents=True)
    (tmp_path / ".commander" / "sprints" / "sprint-1025-plan.json").write_text('{"tickets":[{"number":2290}]}')
    fake = {"found": True, "tail": "AGENT-LOG-<b>LINE"}
    with patch("project_resolver.resolve_project_path", return_value=tmp_path), \
         patch("log_source.read_log", return_value=fake):
        r = TestClient(srv.app).get("/project/commander/logs?sprint=sprint-1025", follow_redirects=False)
    assert r.status_code == 200
    assert "AGENT-LOG-&lt;b&gt;LINE" in r.text and "#2290" in r.text


def test_logs_page__no_sprint_still_redirects_history():
    r = TestClient(srv.app).get("/project/commander/logs", follow_redirects=False)
    assert r.status_code == 302


def test_logs_page__bad_sprint_rejected():
    r = TestClient(srv.app).get("/project/commander/logs?sprint=../x", follow_redirects=False)
    assert r.status_code == 400
