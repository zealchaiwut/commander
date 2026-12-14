"""Issue #2905 — /api/deploy/overview is fast (cached drift) and hides unconfigured envs."""
import sys
import threading
import time
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))


@pytest.fixture()
def ctx(tmp_path):
    import server as srv
    import startup
    from fastapi.testclient import TestClient

    startup._drift_cache.clear()
    startup._pr_cache.clear()
    startup._drift_inflight.clear()
    wd = tmp_path / "wd"
    wd.mkdir()
    merged = {
        "prd": {"host": "local", "branch": "master"},  # unconfigured: no working_dir
        "uat": {"host": "local", "branch": "develop", "working_dir": str(wd), "port": 8001},
    }

    gate = threading.Event()

    def slow_drift(*a, **k):
        gate.wait(10)  # blocks until teardown so it never races the assertions
        return 7

    with patch.object(srv, "_deploy_known_slugs", return_value=["proj"]), \
         patch.object(srv.projects_module, "load_projects", return_value=[{"repo": "o/proj"}]), \
         patch.object(srv, "_resolve_project_slug", return_value="o/proj"), \
         patch.object(srv, "_merged_deploy_config", return_value=merged), \
         patch.object(srv, "_enrich_local_working_dirs", lambda *a, **k: None), \
         patch.object(srv, "_enrich_deploy_readiness", lambda *a, **k: None), \
         patch.object(startup, "_commits_behind", side_effect=slow_drift), \
         patch.object(startup, "_current_commit", return_value="abc1234"), \
         patch.object(startup, "_current_commit_msg", return_value="msg"), \
         patch.object(startup, "_pr_refresh_bg", lambda *a, **k: None):
        yield TestClient(srv.app, raise_server_exceptions=False), startup
    gate.set()
    time.sleep(0.1)  # let leftover background threads finish


def test_cold_cache_slow_drift_responds_under_1s(ctx):
    client, _ = ctx
    t = time.time()
    r = client.get("/api/deploy/overview")
    assert r.status_code == 200
    assert time.time() - t < 1.0
    uat = next(e for e in r.json()["environments"] if e["env"] == "uat")
    assert uat["commits_behind"] is None
    assert uat["drift_age_s"] is None
    assert uat["drift_stale"] is True


def test_unconfigured_environments_not_returned(ctx):
    client, _ = ctx
    envs = client.get("/api/deploy/overview").json()["environments"]
    assert [e["env"] for e in envs] == ["uat"]
    assert all(e["repo"] == "o/proj" for e in envs)


def ctx_wd(client):
    return client.get('/api/deploy/overview').json()['environments'][0]['working_dir']


def test_cached_value_returned_with_age_and_stale_marker(ctx):
    client, st = ctx
    key = f"{ctx_wd(client)}:develop"
    with st._drift_lock:
        st._drift_inflight.discard(key)
        st._drift_cache[key] = {"value": 4, "at": time.time() - 400}
    uat = client.get("/api/deploy/overview").json()["environments"][0]
    assert uat["commits_behind"] == 4
    assert uat["drift_age_s"] >= 400
    assert uat["drift_stale"] is True
    with st._drift_lock:
        st._drift_cache[key] = {"value": 4, "at": time.time() - 5}
    uat = client.get("/api/deploy/overview").json()["environments"][0]
    assert uat["drift_stale"] is False
