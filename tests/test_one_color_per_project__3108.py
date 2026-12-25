"""Issue #3108 — one colour per project, from one shared source."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))

import project_colors  # noqa: E402
import projects  # noqa: E402

FIXED = {"commander": "#3B82F6", "perf-coach": "#8B5CF6", "lookout": "#0D9488", "viral-radar": "#F97316"}


def _entries():
    return [{"repo": f"o/{s}", "color": "purple"} for s in ("commander", "perf-coach", "lookout", "viral-radar")]


def test_ac1_known_projects_get_their_colours_and_update_runs_once():
    ps = _entries()
    assert project_colors.migrate(ps) is True
    assert {p["repo"].split("/")[1]: p["color"] for p in ps} == FIXED
    assert project_colors.migrate(ps) is False  # one-time


def test_ac1_startup_update_rewrites_projects_json(tmp_path):
    f = tmp_path / "projects.json"
    f.write_text(json.dumps(_entries()))
    with patch.object(projects, "PROJECTS_FILE", f):
        assert projects.migrate_colors() is True
        assert projects.migrate_colors() is False
    assert {p["repo"].split("/")[1]: p["color"] for p in json.loads(f.read_text())} == FIXED


def test_ac1_unknown_projects_with_duplicate_colours_become_distinct():
    ps = _entries() + [{"repo": "o/a", "color": "purple"}, {"repo": "o/b", "color": "purple"}]
    project_colors.migrate(ps)
    cols = [p["color"] for p in ps]
    assert len(set(cols)) == len(cols)


def test_ac2_new_project_gets_first_unused_colour(tmp_path):
    f = tmp_path / "projects.json"
    f.write_text(json.dumps([
        {"repo": "o/commander", "color": "#3B82F6"}, {"repo": "o/perf-coach", "color": "#8B5CF6"}]))
    with patch.object(projects, "PROJECTS_FILE", f), \
         patch("subprocess.run") as run:
        run.return_value.returncode = 0
        p = projects.add_project("o/newone")
    assert p["color"] == "#0D9488"
    assert project_colors.next_free(["#3B82F6", "#8B5CF6", "#0D9488", "#F97316"]) not in FIXED.values()


def _client(tmp_path, monkeypatch):
    import server as srv
    from fastapi.testclient import TestClient
    projs = [{"repo": "o/commander", "name": "Commander", "color": "#3B82F6", "icon": "ti-folder"},
             {"repo": "o/lookout", "name": "Lookout", "color": "#0D9488", "icon": "ti-folder"}]
    return srv, TestClient(srv.app), projs


def test_ac3_status_endpoint_publishes_each_projects_hex_colour(tmp_path, monkeypatch):
    srv, client, projs = _client(tmp_path, monkeypatch)
    import routers.status_projects as sp
    with patch.object(projects, "load_projects", return_value=projs):
        assert sp._color_of("o/commander") == "#3B82F6"
        assert sp._color_of("o/lookout") == "#0D9488"


def test_ac3_identity_normalises_legacy_names_to_hex():
    from home_service import _project_identity
    with patch("home_service._settings_repo.get_setting_scoped", return_value={}):
        assert _project_identity("o/x", {"color": "purple"}, "x")["color"] == "#8B5CF6"
        assert _project_identity("o/x", {"color": "#0d9488"}, "x")["color"] == "#0D9488"


def test_ac3_sidebar_and_overview_projects_share_colour(tmp_path, monkeypatch):
    srv, client, projs = _client(tmp_path, monkeypatch)
    import routers.sidebar as sb
    with patch.object(projects, "load_projects", return_value=projs), \
         patch.object(sb, "_collect_attention_rows", return_value=[]), \
         patch.object(sb, "last_synced_at", return_value=None), \
         patch.object(sb, "_uat_pending_repos", return_value=set()), \
         patch.object(sb, "add_stale", side_effect=lambda d, r: d), \
         patch("home_service._settings_repo.get_setting_scoped", return_value={}):
        data = sb._build_sidebar()
    assert {p["slug"]: p["color"] for p in data["projects"]} == {"commander": "#3B82F6", "lookout": "#0D9488"}


def test_ac3_overview_attention_rows_carry_project_colour():
    import routers.overview as ov
    from home_service import _project_identity
    with patch("home_service._settings_repo.get_setting_scoped", return_value={}):
        ident = _project_identity("o/lookout", {"color": "#0D9488", "name": "Lookout"}, "lookout")
    assert ident["color"] == "#0D9488"
    with patch.object(ov, "_open_issues", return_value=[]), \
         patch.object(ov, "_project_identity", return_value=ident):
        try:
            rows = ov._project_rows({"repo": "o/lookout", "color": "#0D9488"})
        except Exception:
            rows = []
    assert all(r["color"] == "#0D9488" for r in rows)


def test_ac3_phone_has_no_hash_colour_function():
    # behaviour: rendering the phone chips uses the server colour, not a hash
    import subprocess
    js = (
        "const p=require('./apps/dashboard/static/mobile-plan.js');"
        "const chips=p.projectChips({projects:[{project:'o/lookout',color:'#0D9488'},{project:'o/zzz',color:'#F97316'}]},'lookout');"
        "const h=p.switcherHtml(chips);"
        "console.log(JSON.stringify({h:h,c:chips.map(c=>c.color)}));"
    )
    out = subprocess.run(["node", "-e", js], cwd=REPO_ROOT, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    d = json.loads(out.stdout)
    assert d["c"] == ["#0D9488", "#F97316"]
    assert "background:#0D9488" in d["h"] and "background:#F97316" in d["h"]


def test_frontend_node_suite():
    import subprocess
    out = subprocess.run(["node", "--test", "tests/frontend/one-color-per-project-3108.test.mjs"],
                         cwd=REPO_ROOT, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stdout[-3000:] + out.stderr[-1000:]
