"""#2847: POST /api/issues/{n}/reopen backs the Undo toast (mocked GitHub)."""
from unittest.mock import patch
from fastapi.testclient import TestClient


def test_reopen_endpoint_restores_issue():
    import server as srv
    c = TestClient(srv.app)
    with patch("github_client.reopen_issue") as ro, \
         patch("github_client.get_repo_for_operation", return_value="o/r"), \
         patch("routers.issues.invalidate_board"):
        r = c.post("/api/issues/7/reopen?repo=o/r")
    assert r.status_code == 200 and r.json() == {"ok": True}
    ro.assert_called_once_with(7, repo_name="o/r")
