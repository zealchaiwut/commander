"""Issue #2491 - each env card's working_dir comes from that env's own dir."""
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

REPO_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))

DIRS = {
    "prd": "/x/commander/prd",
    "uat": "/x/commander/uat",
    "coder": "/x/commander/coder",
    "tester": "/x/commander/tester",
}
PROJECTS = [{"repo": "zealchaiwut/commander", "name": "commander", "environments": DIRS}]


@pytest.fixture()
def ctx():
    from sqlalchemy import text
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    with engine.connect() as conn:
        conn.execute(text("""CREATE TABLE settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT NOT NULL, project TEXT,
            key TEXT NOT NULL, value TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(scope, project, key))"""))
        conn.commit()
    for mod in ("server", "services.sprint_manager.settings_repo",
                "services.sprint_manager.deploy_config_schema",
                "services.sprint_manager.deploy_actions",
                "services.sprint_manager.render_actions"):
        sys.modules.pop(mod, None)
    import server as srv
    import services.sprint_manager.settings_repo as sr
    sr._session_factory = sessionmaker(bind=engine)
    from fastapi.testclient import TestClient
    with patch.object(srv.projects_module, "load_projects", return_value=PROJECTS), \
         patch.object(srv, "_settings_repo", sr), \
         patch.object(srv.projects_module, "get_project_environments",
                      return_value=dict(DIRS)):
        yield TestClient(srv.app, raise_server_exceptions=False), srv


def _cards(client):
    r = client.get("/api/deploy/overview")
    assert r.status_code == 200, r.text
    return {e["env"]: e for e in r.json()["environments"] if e["project"] == "commander"}


def test_uat_does_not_inherit_prd_working_dir(ctx):
    client, _ = ctx
    cards = _cards(client)
    assert cards["uat"]["working_dir"] == DIRS["uat"]


def test_shared_working_dir_seed_does_not_leak(ctx):
    client, srv = ctx
    cfg = srv._merged_deploy_config("commander", "zealchaiwut/commander")
    assert cfg["uat"].get("shared_working_dir") == "prd"
    srv._enrich_local_working_dirs("zealchaiwut/commander", cfg)
    assert cfg["uat"]["working_dir"] == DIRS["uat"]
    assert cfg["prd"]["working_dir"] == DIRS["prd"]


def test_overview_each_env_own_dir(ctx):
    client, _ = ctx
    cards = _cards(client)
    assert cards
    for env, card in cards.items():
        if card.get("host") == "local":
            assert card["working_dir"] == DIRS[env], env


def test_overview_agrees_with_environments_endpoint(ctx):
    client, _ = ctx
    cards = _cards(client)
    r = client.get("/api/projects/commander/environments")
    assert r.status_code == 200, r.text
    local = {e["env"]: e["local_directory"] for e in r.json()["environments"]}
    for env, card in cards.items():
        assert card["working_dir"] == local[env]


def test_shared_seed_is_fallback_for_env_without_own_dir():
    from services.sprint_manager import deploy_config_schema as dcs
    resp = {"uat": {"host": "local", "shared_working_dir": "prd"}}
    dcs.enrich_local_working_dirs(resp, {"prd": "/p"})
    assert resp["uat"]["working_dir"] == "/p"


@pytest.mark.parametrize("modpath", ["startup", "routers.settings_service", "routers.environments"])
def test_every_duplicate_wrapper_resolves_own_dir(modpath):
    import importlib
    import server  # noqa: F401
    mod = importlib.import_module(modpath)
    resp = {"uat": {"host": "local", "shared_working_dir": "prd"},
            "prd": {"host": "local"}}
    with patch.object(mod.projects_module, "get_project_environments", return_value=dict(DIRS)):
        mod._enrich_local_working_dirs("zealchaiwut/commander", resp)
    assert resp["uat"]["working_dir"] == DIRS["uat"]
    assert resp["prd"]["working_dir"] == DIRS["prd"]
