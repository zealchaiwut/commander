"""Issue #3109 — every registered project gets an Environments group; Lookout/Viral Radar display-only."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))
sys.path.insert(0, str(REPO_ROOT / "services" / "sprint_manager"))

PROJECTS = [
    {"repo": "o/commander", "name": "Commander", "color": "blue"},
    {"repo": "o/perf-coach", "name": "Perf Coach", "color": "green"},
    {"repo": "o/lookout", "name": "Lookout", "color": "red"},
    {"repo": "o/viral-radar", "name": "Viral Radar", "color": "purple"},
    {"repo": "o/brandnew", "name": "Brand New", "color": "gray"},
]


@pytest.fixture()
def client(tmp_path):
    import server as srv
    import startup
    from fastapi.testclient import TestClient
    import deploy_config_schema as dcs

    startup._drift_cache.clear()
    startup._pr_cache.clear()
    startup._drift_inflight.clear()

    def merged(slug, repo):
        return dcs.merge_seed(dcs.seed_for(slug), {})

    with patch.object(srv, "_deploy_known_slugs", return_value=[]), \
         patch.object(srv.projects_module, "load_projects", return_value=PROJECTS), \
         patch.object(srv, "_merged_deploy_config", side_effect=merged), \
         patch.object(srv, "_enrich_local_working_dirs", lambda *a, **k: None), \
         patch.object(startup, "_commits_behind", return_value=0), \
         patch.object(startup, "_current_commit", return_value="abc1234"), \
         patch.object(startup, "_current_commit_msg", return_value="msg"), \
         patch.object(startup, "_pr_refresh_bg", lambda *a, **k: None):
        yield TestClient(srv.app, raise_server_exceptions=False)


def _data(client):
    r = client.get("/api/deploy/overview")
    assert r.status_code == 200
    return r.json()


def test_lookout_and_viral_radar_uat_added_with_port_and_branch(client):
    envs = {(e["project"], e["env"]): e for e in _data(client)["environments"]}
    lo = envs[("lookout", "uat")]
    vr = envs[("viral-radar", "uat")]
    assert (lo["port"], lo["branch"]) == (8900, "develop")
    assert (vr["port"], vr["branch"]) == (60999, "develop")
    assert lo["working_dir"].endswith("/lookout/uat")
    assert vr["working_dir"].endswith("/viral-radar/uat")


def test_action_buttons_off_for_display_only(client):
    envs = {(e["project"], e["env"]): e for e in _data(client)["environments"]}
    for key in (("lookout", "uat"), ("viral-radar", "uat")):
        e = envs[key]
        for k in ("deploy", "restart", "stop", "start"):
            assert e[f"{k}_ready"] is False, (key, k)
            assert e[f"{k}_errors"]


def test_branch_commit_status_drift_present(client):
    envs = {(e["project"], e["env"]): e for e in _data(client)["environments"]}
    for key in (("lookout", "uat"), ("viral-radar", "uat")):
        e = envs[key]
        assert e["branch"] == "develop"
        assert "commits_behind" in e and "git_sha" in e


def test_every_registered_project_listed_in_sidebar_order_with_names(client):
    projs = _data(client)["projects"]
    assert [p["project"] for p in projs] == ["commander", "perf-coach", "lookout", "viral-radar", "brandnew"]
    assert [p["name"] for p in projs][1] == "Perf Coach"
    by = {p["project"]: p for p in projs}
    assert by["brandnew"]["set_up"] is False
    assert by["lookout"]["set_up"] is True


def test_migration_adds_missing_projects_once(tmp_path):
    import projects
    f = tmp_path / "projects.json"
    f.write_text(json.dumps([{"repo": "o/lookout", "name": "Lookout"}]))
    with patch.object(projects, "PROJECTS_FILE", f):
        assert projects.migrate_3109_display_projects() is True
        data = json.loads(f.read_text())
        slugs = {p["repo"].split("/")[-1]: p for p in data}
        assert slugs["lookout"]["environments"]["uat"].endswith("/lookout/uat")
        assert "viral-radar" in slugs
        assert projects.migrate_3109_display_projects() is False  # idempotent
