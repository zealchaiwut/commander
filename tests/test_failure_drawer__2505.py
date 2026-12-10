"""#2505 — spec body endpoints + frontend behavioural suite (Node)."""
import shutil, subprocess, sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from routers import issues  # noqa: E402


def _client():
    app = FastAPI()
    app.include_router(issues.router)
    return TestClient(app)


def test_get_issue_body_returns_real_data():
    with patch.object(issues.github_client, "get_issue", return_value={"title": "T", "body": "spec"}) as g:
        r = _client().get("/api/issues/7/body", params={"project": "o/r"})
    assert r.status_code == 200 and r.json() == {"number": 7, "title": "T", "body": "spec"}
    g.assert_called_once_with(7, repo_name="o/r")


def test_put_issue_body_saves():
    with patch.object(issues.github_client, "update_issue_body") as u:
        r = _client().put("/api/issues/7/body", json={"body": "new", "project": "o/r"})
    assert r.status_code == 200 and r.json() == {"ok": True}
    u.assert_called_once_with(7, "new", repo_name="o/r")


@pytest.mark.skipif(not shutil.which("node"), reason="node required")
def test_frontend_drawer_behaviour():
    p = subprocess.run(["node", "--test", "tests/frontend/failure-drawer-2505.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
