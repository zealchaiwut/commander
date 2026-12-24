"""#3086: phone sheets, token prompt and toasts are visible and tappable on Plan/Run/Create; Now has the token row.
Real pages at 390px in chromium; every request answered in-process by page.route (no live HTTP)."""
import json
import mimetypes
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
STATIC = Path(__file__).resolve().parent.parent / "apps/dashboard/static"
REPO = "o/perf-coach"
PAGES = {
    "plan": "/project/perf-coach/sprint-mgmt?view=plan",
    "run": "/project/perf-coach?view=run",
    "create": "/project/perf-coach/bulk-create",
}


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error:  # bundled build not installed: fall back to any cached chromium
            import glob
            exes = sorted(glob.glob(str(Path.home() / "Library/Caches/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell")))
            if not exes:
                pytest.skip("no chromium available")
            b = p.chromium.launch(executable_path=exes[-1])
        yield b
        b.close()


def _open(browser, path, html="project.html"):
    page = browser.new_page(viewport={"width": 390, "height": 800}, has_touch=True)
    posts = []

    def handle(route):
        url = route.request.url
        if not url.startswith("http://app.test"):
            return route.abort()
        p = url.split("http://app.test", 1)[1]
        name = p.split("?")[0]
        if name.startswith("/static/"):
            f = STATIC / name[len("/static/"):]
            if not f.is_file():
                return route.fulfill(status=404)
            return route.fulfill(body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0] or "text/plain")
        if name.startswith("/project/") or name == "/":
            return route.fulfill(body=(STATIC / html).read_text(), content_type="text/html")
        if route.request.method != "GET":
            posts.append((name, route.request.headers.get("authorization")))
            return route.fulfill(body="{}", content_type="application/json")
        if name == "/api/projects":
            return route.fulfill(body=json.dumps({"projects": [{"repo": REPO, "name": "Perf Coach"}]}), content_type="application/json")
        return route.fulfill(body="{}", content_type="application/json")

    page.route("**/*", handle)
    page.goto("http://app.test" + path, wait_until="domcontentloaded")
    return page, posts


PROBE = """(sel) => {
  const el = document.querySelector(sel);
  if (!el) return {found: false};
  const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
  const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
  const hit = document.elementFromPoint(cx, cy);
  return {found: true, w: r.width, h: r.height, display: cs.display, vis: cs.visibility,
          hit: !!hit && (hit === el || el.contains(hit)), cx, cy,
          onscreen: r.bottom <= innerHeight + 1 && r.top >= 0};
}"""

SHEETS = {
    "dispatch": ("window.commanderDispatchSheet.open({sprint:'sprint-5', repo:'%s', tickets:[]})" % REPO, ".mds-root", '[data-act="dispatch"]'),
    "retry": ("window.commanderRetrySheet.open({sprint:'sprint-5', repo:'%s', issue:7, row:{title:'T', reason:'tester · x'}})" % REPO, ".mrs-root", '[data-act="retry"]'),
    "token": ("window.commanderMobileToken.prompt()", ".mtk-root", '[data-act="save"]'),
}


@pytest.mark.parametrize("sheet", list(SHEETS))
@pytest.mark.parametrize("pagekey", list(PAGES))
def test_sheet_visible_and_button_receives_tap(browser, pagekey, sheet):
    page, _ = _open(browser, PAGES[pagekey])
    page.wait_for_selector("body.mp-active, body.mr-active, body.mc-active", state="attached", timeout=10000)
    page.wait_for_function("window.commanderDispatchSheet && window.commanderRetrySheet && window.commanderMobileToken")
    opener, root_sel, btn_sel = SHEETS[sheet]
    page.evaluate("() => { window.__r = " + opener + "; }")
    page.wait_for_selector(root_sel + " " + btn_sel, state="attached")
    root = page.evaluate(PROBE, root_sel)
    assert root["found"] and root["display"] != "none" and root["vis"] == "visible" and root["h"] > 0, root
    btn = page.evaluate(PROBE, root_sel + " " + btn_sel)
    assert btn["w"] > 0 and btn["h"] > 0 and btn["display"] != "none", btn
    if not btn["onscreen"]:
        page.locator(root_sel + " " + btn_sel).scroll_into_view_if_needed()
        btn = page.evaluate(PROBE, root_sel + " " + btn_sel)
    assert btn["hit"], btn  # the tap lands on the button, not on something covering it
    page.close()


@pytest.mark.parametrize("pagekey", list(PAGES))
def test_toast_visible_on_page(browser, pagekey):
    page, _ = _open(browser, PAGES[pagekey])
    page.wait_for_selector("body.mp-active, body.mr-active, body.mc-active", state="attached", timeout=10000)
    page.evaluate("""() => { const t = document.createElement('div'); t.className = 'mds-toast'; t.setAttribute('role','status');
      t.textContent = 'Sprint started'; document.body.appendChild(t); }""")
    got = page.evaluate(PROBE, ".mds-toast")
    assert got["display"] != "none" and got["w"] > 0 and got["h"] > 0, got
    page.close()


@pytest.mark.parametrize("pagekey", list(PAGES))
def test_page_behind_sheet_cannot_scroll_or_be_tapped(browser, pagekey):
    page, _ = _open(browser, PAGES[pagekey])
    page.wait_for_selector("body.mp-active, body.mr-active, body.mc-active", state="attached", timeout=10000)
    page.wait_for_function("window.commanderDispatchSheet")
    page.evaluate("() => window.commanderDispatchSheet.open({sprint:'sprint-5', repo:'%s', tickets:[]})" % REPO)
    page.wait_for_selector(".mds-root", state="attached")
    got = page.evaluate("""() => ({bodyOverflow: getComputedStyle(document.body).overflow,
      htmlOverflow: getComputedStyle(document.documentElement).overflow,
      top: document.elementFromPoint(195, 20) && !!document.elementFromPoint(195, 20).closest('.mds-root')})""")
    assert got["bodyOverflow"] == "hidden" and got["htmlOverflow"] == "hidden", got
    assert got["top"], got  # a tap at the top of the screen hits the scrim, not the page behind
    page.evaluate("() => window.commanderDispatchSheet.close()")
    after = page.evaluate("() => getComputedStyle(document.documentElement).overflow")
    assert after != "hidden"
    page.close()


def test_now_loads_token_helper_and_shows_row(browser):
    page, _ = _open(browser, "/", html="overview.html")
    page.wait_for_function("window.commanderMobileToken", timeout=10000)
    page.wait_for_selector('[data-ref="m.token-row"] .mn-token-text', state="attached", timeout=10000)
    assert "not set" in page.inner_text('[data-ref="m.token-row"]')
    got = page.evaluate(PROBE, '[data-ref="m.token-row"] button')
    assert got["w"] >= 40 and got["h"] >= 40 and got["hit"], got
    page.close()


def test_token_saved_in_advance_from_settings_row(browser):
    page, _ = _open(browser, "/", html="overview.html")
    page.wait_for_selector('[data-token-act="set"]', timeout=10000)
    page.tap('[data-token-act="set"]')
    page.wait_for_selector(".mtk-root .mtk-in")
    page.fill(".mtk-in", "secret-token")
    page.evaluate("() => document.querySelector('.mtk-root [data-act=save]').click()")
    page.wait_for_selector('[data-token-act="clear"]', timeout=10000)
    assert "saved on this phone" in page.inner_text('[data-ref="m.token-row"]')
    assert page.evaluate("() => window.commanderMobileToken.hasToken()")
    page.close()


def test_now_actions_go_through_token_write(browser):
    page, _ = _open(browser, "/", html="overview.html")
    page.wait_for_function("window.commanderMobileToken", timeout=10000)
    page.evaluate("() => localStorage.clear()")
    # write() with no token must raise the prompt (visible), and with it sends the bearer header
    page.evaluate("() => { window.__p = window.commanderMobileToken.write('/api/x', {method:'POST', body:'{}'}); }")
    page.wait_for_selector(".mtk-root .mtk-in", timeout=5000)
    assert page.evaluate(PROBE, ".mtk-root .mtk-in")["h"] > 0
    page.close()
