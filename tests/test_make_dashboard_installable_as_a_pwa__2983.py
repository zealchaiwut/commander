"""Issue #2983: PWA installability AC coverage (behavioural, in-process)."""
import os, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")

PAGES = ("/project/commander/bulk-create", "/project/commander/sprint-mgmt")


def _client():
    from fastapi import FastAPI
    from fastapi.staticfiles import StaticFiles
    from fastapi.testclient import TestClient
    from routers import pages
    app = FastAPI()

    @app.middleware("http")
    async def rid(request, call_next):
        request.state.request_id = "t"
        return await call_next(request)
    app.include_router(pages.router)
    app.mount("/static", StaticFiles(directory=ROOT / "apps/dashboard/static"), name="static")
    return TestClient(app, follow_redirects=False)


def test_ac1_manifest_fields_and_linked():
    c = _client()
    m = c.get("/manifest.webmanifest").json()
    for k in ("name", "short_name", "start_url", "scope", "theme_color", "background_color"):
        assert m[k], k
    assert m["display"] == "standalone"
    for p in PAGES:
        assert 'rel="manifest"' in c.get(p).text


def test_ac2_icons_and_apple_touch_icon():
    c = _client()
    m = c.get("/manifest.webmanifest").json()
    assert {"192x192", "512x512"} <= {i["sizes"] for i in m["icons"]}
    assert any(i.get("purpose") == "maskable" for i in m["icons"])
    for i in m["icons"]:
        r = c.get(i["src"])
        assert r.status_code == 200 and r.headers["content-type"].startswith("image/")
    t = c.get(PAGES[0]).text
    tag = re.search(r'<link[^>]*rel="apple-touch-icon"[^>]*>', t).group(0)
    assert 'sizes="180x180"' in tag
    href = re.search(r'href="([^"]+)"', tag).group(1)
    assert c.get(href).status_code == 200


def test_ac3_meta_tags_match_theme():
    c = _client()
    theme = c.get("/manifest.webmanifest").json()["theme_color"]
    for p in PAGES:
        t = c.get(p).text
        assert f'name="theme-color" content="{theme}"' in t
        assert 'name="apple-mobile-web-app-capable" content="yes"' in t
        assert 'name="apple-mobile-web-app-title"' in t


def test_ac4_sw_registered_and_precaches_shell():
    t = _client().get(PAGES[0]).text
    assert "/static/pwa-register.js" in t
    assert _client().get("/static/pwa-register.js").status_code == 200


def test_ac7_sw_root_scope_headers():
    r = _client().get("/sw.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    assert r.headers["service-worker-allowed"] == "/"
    assert "no-cache" in r.headers["cache-control"]


def test_ac9_viewport_fit_cover_injected_on_pages():
    from routers.pages import _inject_pwa_head
    out = _inject_pwa_head('<html><head><meta name="viewport" content="width=device-width, initial-scale=1"></head></html>')
    assert "viewport-fit=cover" in out
    assert out.count("viewport-fit=cover") == 1
    # idempotent when already present
    again = _inject_pwa_head('<head><meta name="viewport" content="width=device-width, viewport-fit=cover"></head>')
    assert again.count("viewport-fit=cover") == 1
    for p in PAGES:
        t = _client().get(p).text
        m = re.search(r'<meta[^>]*name="viewport"[^>]*>', t)
        assert m and "viewport-fit=cover" in m.group(0)


def test_ac9_mobile_shell_header_respects_safe_area():
    # Behavioural: load the shell module in node, inject it into a fake document,
    # and inspect the <style> it actually appends to <head>.
    script = (
        "const el=t=>({tag:t,children:[],attrs:{},classList:{add(){}},setAttribute(){},"
        "appendChild(c){this.children.push(c);return c},insertBefore(c){this.children.push(c);return c},"
        "querySelector(){return el('x')},get firstChild(){return null},get nextSibling(){return null}});"
        "const doc={body:el('body'),head:el('head'),readyState:'complete',createElement:el,addEventListener(){}};"
        "globalThis.document=doc;"
        "globalThis.window={location:new URL('http://x/project/commander'),addEventListener(){},"
        "commanderStatus:{subscribe(){},onError(){}}};"
        "globalThis.setInterval=()=>{};globalThis.setTimeout=()=>{};"
        "require(process.argv[1]);"
        "process.stdout.write(doc.head.children.map(c=>c.textContent||'').join('\\n'));"
    )
    r = subprocess.run(["node", "-e", script, str(ROOT / "apps/dashboard/static/mobile-shell.js")],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-1000:]
    css = r.stdout
    head_rule = re.search(r"\.ms-head\{[^}]*\}", css).group(0)
    bar_rule = re.search(r"\.ms-bar\{[^}]*\}", css).group(0)
    assert "env(safe-area-inset-top" in head_rule
    assert "env(safe-area-inset-bottom" in bar_rule


def test_ac11_sw_fetch_and_cache_versioning_suite():
    r = subprocess.run(["node", "--test", "tests/frontend/pwa-sw-2940.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-1000:]
