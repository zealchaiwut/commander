"""#3084: phone Plan and Run open the phone page. In-process only; the browser
tests answer every request through page.route (no live HTTP). Mobile checks run
the real pages at 390 px."""
import json
import mimetypes
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pytest

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT), str(ROOT / "apps" / "dashboard")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
STATIC = ROOT / "apps/dashboard/static"
HEADLESS = Path.home() / "Library/Caches/ms-playwright"
REPO = "o/perf-coach"


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    import server as srv
    return TestClient(srv.app, follow_redirects=False)


# AC1: the redirect keeps the query string
@pytest.mark.parametrize("qs", ["view=plan", "view=run", "view=history&filter=failed"])
def test_redirect_keeps_query(client, qs):
    r = client.get(f"/project/perf-coach?{qs}")
    assert r.status_code in (301, 302, 307)
    assert r.headers["location"] == f"/project/perf-coach/sprint-mgmt?{qs}"


def test_redirect_without_query_has_no_stray_question_mark(client):
    r = client.get("/project/perf-coach")
    assert r.headers["location"] == "/project/perf-coach/sprint-mgmt"


sync_api = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def browser():
    exe = sorted(HEADLESS.glob("chromium_headless_shell-*/chrome-headless-shell-mac-x64/chrome-headless-shell"))
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:
            if not exe:
                pytest.skip("no chromium")
            b = p.chromium.launch(executable_path=str(exe[-1]))
        yield b
        b.close()


STATUS = {"projects": [
    {"project": REPO, "running": {"label": "sprint-7", "done": 1, "failed": 0, "running": 1, "queued": 2, "total": 4, "current_issue": 5}},
    {"project": "o/idle-one"}]}


def _open(browser, url, width=390, page_file="project.html"):
    page = browser.new_page(viewport={"width": width, "height": 800})

    def handle(route):
        u = route.request.url
        if not u.startswith("http://app.test"):
            return route.abort()
        path = u.split("http://app.test", 1)[1]
        name = path.split("?")[0]
        if name.startswith("/static/"):
            f = STATIC / name[len("/static/"):]
            if not f.is_file():
                return route.fulfill(status=404)
            return route.fulfill(body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0] or "text/plain")
        if name.startswith("/api/status"):
            return route.fulfill(body=json.dumps(STATUS), content_type="application/json")
        if name == "/api/projects":
            return route.fulfill(body=json.dumps({"projects": [{"repo": REPO, "name": "Perf Coach"}]}), content_type="application/json")
        if name.startswith("/api/"):
            return route.fulfill(body="{}", content_type="application/json")
        return route.fulfill(body=(STATIC / page_file).read_text(), content_type="text/html")

    page.route("**/*", handle)
    page.goto("http://app.test" + url, wait_until="domcontentloaded")
    return page


def _tab_state(page):
    return page.evaluate("""() => [...document.querySelectorAll('.ms-bar .ms-tab')].map(a => {
      const r = a.getBoundingClientRect(), cs = getComputedStyle(a);
      return {tab: a.dataset.tab, on: a.classList.contains('on'), current: a.getAttribute('aria-current'),
              href: a.getAttribute('href'), visible: r.width >= 40 && r.height >= 40 && cs.visibility === 'visible' && cs.display !== 'none',
              inView: r.right <= innerWidth && r.left >= 0}; })""")


# AC3: phone visit to sprint-mgmt with no view opens the phone Plan page
def test_phone_bare_sprint_mgmt_shows_phone_plan(browser):
    page = _open(browser, "/project/perf-coach/sprint-mgmt")
    page.wait_for_selector(".mp-root", state="visible", timeout=10000)
    assert page.evaluate("document.body.classList.contains('mp-active')")
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    page.close()


def test_desktop_bare_sprint_mgmt_still_desktop(browser):
    page = _open(browser, "/project/perf-coach/sprint-mgmt", width=1440)
    page.wait_for_timeout(1500)
    assert not page.evaluate("document.body.classList.contains('mp-active')")
    assert page.evaluate("getComputedStyle(document.querySelector('.mp-root') || document.body).display") != "flex" or not page.query_selector(".mp-root")
    page.close()


# AC4: bottom bar highlights the page you're on
def test_tab_bar_highlights_plan_on_bare_sprint_mgmt(browser):
    page = _open(browser, "/project/perf-coach/sprint-mgmt")
    page.wait_for_selector(".ms-bar .ms-tab", state="visible", timeout=10000)
    tabs = {t["tab"]: t for t in _tab_state(page)}
    assert tabs["plan"]["on"] and tabs["plan"]["current"] == "page" and tabs["plan"]["visible"], tabs
    assert not tabs["now"]["on"] and not tabs["create"]["on"], tabs
    page.close()


def test_tab_bar_highlights_plan_on_view_plan(browser):
    page = _open(browser, "/project/perf-coach/sprint-mgmt?view=plan")
    page.wait_for_selector(".ms-bar .ms-tab", state="visible", timeout=10000)
    tabs = {t["tab"]: t for t in _tab_state(page)}
    assert tabs["plan"]["on"] and tabs["plan"]["current"] == "page", tabs
    page.close()


def test_tab_bar_highlights_now_on_overview(browser):
    page = _open(browser, "/", page_file="overview.html")
    page.wait_for_selector(".ms-bar .ms-tab", state="visible", timeout=10000)
    tabs = {t["tab"]: t for t in _tab_state(page)}
    assert tabs["now"]["on"] and not tabs["plan"]["on"], tabs
    page.close()


# AC2: mobile links go straight to /project/<slug>/sprint-mgmt?view=… with no redirect
def test_plan_tab_link_is_direct_and_does_not_redirect(browser, client):
    page = _open(browser, "/project/perf-coach/sprint-mgmt?view=plan")
    page.wait_for_selector(".ms-bar .ms-tab", state="visible", timeout=10000)
    tabs = {t["tab"]: t for t in _tab_state(page)}
    href = tabs["plan"]["href"]
    assert tabs["plan"]["visible"] and tabs["plan"]["inView"]
    assert urlsplit(href).path.endswith("/sprint-mgmt") and urlsplit(href).query == "view=plan", href
    assert client.get(href).status_code == 200  # no redirect hop
    page.close()


def test_now_cards_link_directly_to_sprint_mgmt(browser, client):
    page = _open(browser, "/", page_file="overview.html")
    page.wait_for_selector("a.mn-run", state="visible", timeout=10000)
    run = page.evaluate("""() => { const a = document.querySelector('a.mn-run'), r = a.getBoundingClientRect();
      return {href: a.getAttribute('href'), w: r.width, h: r.height, right: r.right}; }""")
    assert run["h"] >= 44 and run["right"] <= 390, run
    assert urlsplit(run["href"]).path == "/project/perf-coach/sprint-mgmt" and urlsplit(run["href"]).query == "view=run", run
    assert client.get(run["href"]).status_code == 200
    idle = page.evaluate("""() => { const a = document.querySelector('.mn-idle a.mn-btn'), r = a.getBoundingClientRect();
      return {href: a.getAttribute('href'), h: r.height, right: r.right}; }""")
    assert urlsplit(idle["href"]).path == "/project/idle-one/sprint-mgmt" and urlsplit(idle["href"]).query == "view=plan", idle
    assert idle["right"] <= 390 and idle["h"] >= 30, idle
    assert client.get(idle["href"]).status_code == 200
    page.close()
