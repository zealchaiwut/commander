"""Issue #2940: PWA. Pages served in-process; SW behaviour exercised under node."""
import os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")


def _client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers import pages
    app = FastAPI()

    @app.middleware("http")
    async def rid(request, call_next):
        request.state.request_id = "t"
        return await call_next(request)
    app.include_router(pages.router)
    app.mount("/static", __import__("fastapi.staticfiles", fromlist=["x"]).StaticFiles(directory=ROOT / "apps/dashboard/static"), name="static")
    return TestClient(app, follow_redirects=False)


def test_manifest_fields_and_icons_reachable():
    c = _client()
    r = c.get("/manifest.webmanifest")
    assert r.status_code == 200
    m = r.json()
    for k in ("name", "short_name", "start_url", "theme_color", "background_color"):
        assert m[k]
    assert m["display"] == "standalone"
    sizes = {i["sizes"] for i in m["icons"]}
    assert {"192x192", "512x512"} <= sizes
    assert any(i.get("purpose") == "maskable" for i in m["icons"])
    for i in m["icons"]:
        assert c.get(i["src"]).status_code == 200, i["src"]


def test_html_head_has_pwa_tags():
    for path in ("/project/commander/bulk-create", "/project/commander/sprint-mgmt"):
        t = _client().get(path).text
        assert 'rel="manifest"' in t and 'name="theme-color"' in t
        assert 'rel="apple-touch-icon"' in t and "apple-mobile-web-app-capable" in t
        assert "/static/pwa-register.js" in t


def test_sw_served_from_root_with_scope_header():
    r = _client().get("/sw.js")
    assert r.status_code == 200
    assert "javascript" in r.headers["content-type"]
    assert r.headers["service-worker-allowed"] == "/"


def test_runbook_exists_and_states_operator_applies():
    t = (ROOT / "docs/runbooks/mobile-pwa-https.md").read_text().lower()
    assert "tailscale serve" in t and "operator" in t and "roll back" in t


def test_sw_and_register_behaviour_suite():
    r = subprocess.run(["node", "--test", "tests/frontend/pwa-sw-2940.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
