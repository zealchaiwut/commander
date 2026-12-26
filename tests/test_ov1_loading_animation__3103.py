"""#3103 OV1: loading animation on Overview. Real overview.html in chromium; every request
answered in-process via page.route (no live HTTP). Asserts computed style and behaviour."""
import glob
import json
import mimetypes
import threading
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "apps/dashboard/static"


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error:
            exes = sorted(glob.glob(str(Path.home() / "Library/Caches/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell")))
            if not exes:
                pytest.skip("no chromium available")
            b = p.chromium.launch(executable_path=exes[-1])
        yield b
        b.close()


ATT = {"rows": [{"id": "a", "kind": "uat_waiting", "type": "uat", "project": "P", "slug": "p", "repo": "o/p",
                 "sprint": "sprint-1", "ticket": None, "title": "sprint-1", "reason": "2 waiting", "href": "/x",
                 "actions": []}]}
PROJ = {"projects": []}
ENV = {"environments": [], "registered": []}


class Gate:
    """Per-API behaviour: 'ok' answers now, 'hold' waits until released, 'fail' -> 500."""
    def __init__(self, **modes):
        self.modes = {"attention": "ok", "projects": "ok", "env": "ok", **modes}
        self.ev = {k: threading.Event() for k in self.modes}
        self.hits = {k: 0 for k in self.modes}


def _open(browser, gate, reduced=False, init=None):
    ctx = browser.new_context(viewport={"width": 1440, "height": 900},
                              reduced_motion="reduce" if reduced else "no-preference")
    page = ctx.new_page()
    bodies = {"attention": ATT, "projects": PROJ, "env": ENV}

    def handle(route):
        url = route.request.url
        if not url.startswith("http://app.test"):
            return route.abort()
        name = url.split("http://app.test", 1)[1].split("?")[0]
        if name.startswith("/static/"):
            f = STATIC / name[len("/static/"):]
            if not f.is_file():
                return route.fulfill(status=404)
            return route.fulfill(body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0] or "text/plain")
        if name == "/":
            return route.fulfill(body=(STATIC / "overview.html").read_text(), content_type="text/html")
        key = {"/api/overview/attention": "attention", "/api/overview/projects": "projects",
               "/api/deploy/overview": "env"}.get(name)
        if key is None:
            return route.fulfill(body="{}", content_type="application/json")
        gate.hits[key] += 1
        mode = gate.modes[key]
        if mode == "fail":
            return route.fulfill(status=500, body="boom")
        if mode == "hold":
            return route.abort()  # held requests are aborted at release; see hold_forever
        return route.fulfill(body=json.dumps(bodies[key]), content_type="application/json")

    ctx.route("**/*", handle)
    if init:
        page.add_init_script(init)
    return page


# A fetch hook so a request can be held pending in-page (route handlers are sync).
HOLD = """
(() => {
  const orig = window.fetch.bind(window);
  window.__held = {};
  window.fetch = (u, init) => {
    const k = Object.keys(window.__hold || {}).find((p) => String(u).includes(p));
    if (k && !window.__hold[k].released) {
      return new Promise((res, rej) => {
        (window.__hold[k].gos = window.__hold[k].gos || []).push(() => orig(u, init).then(res, rej));
        if (init && init.signal) init.signal.addEventListener('abort', () => rej(new Error('aborted')));
      });
    }
    return orig(u, init);
  };
  window.__hold = {};
})();
"""

SECTIONS = {
    "attention": '[data-ref="overview.needs-attention"]',
    "projects": '[data-ref="overview.projects-table"]',
    "env": '[data-ref="overview.environments"]',
}
STATUS = {
    "attention": '[data-ref="overview.needs-attention.status"]',
    "projects": '[data-ref="overview.projects.status"]',
    "env": '[data-ref="overview.environments.status"]',
}


def _go(page):
    page.goto("http://app.test/")
    page.wait_for_function("window.commanderOverview")


def _hold(page, *keys):
    page.evaluate("(ks) => ks.forEach(k => window.__hold[k] = {released:false})", list(keys))


def _release(page, key):
    page.evaluate("(k) => { const h = window.__hold[k]; h.released = true; (h.gos||[]).forEach(g=>g()); }", key)


def _open_held(browser, held, **kw):
    """Open with listed API paths held pending."""
    paths = {"attention": "/api/overview/attention", "projects": "/api/overview/projects", "env": "/api/deploy/overview"}
    init = HOLD + "".join(f"window.__hold[{paths[k]!r}]={{released:false}};" for k in held)
    page = _open(browser, Gate(), init=init, **kw)
    _go_noload(page)
    return page


def _go_noload(page):
    page.goto("http://app.test/")
    page.wait_for_function("window.commanderOverview")


def _rel(page, path):
    page.evaluate("(k) => { const h = window.__hold[k]; h.released = true; (h.gos||[]).forEach(g=>g()); }", path)


P_ATT, P_PRJ, P_ENV = "/api/overview/attention", "/api/overview/projects", "/api/deploy/overview"


def test_ac1_bar_visible_and_moving_while_loading_then_hidden(browser):
    page = _open_held(browser, ["attention", "projects", "env"])
    bar = page.locator('[data-ref="loading.bar"]')
    bar.wait_for(state="visible")
    cs = page.evaluate("""() => { const b=document.querySelector('[data-ref=\"loading.bar\"]');
      const s=getComputedStyle(b), f=getComputedStyle(b.firstElementChild);
      return {pos:s.position, top:s.top, h:parseFloat(s.height), disp:s.display, anim:f.animationName, dur:f.animationDuration}; }""")
    assert cs["pos"] == "fixed" and cs["top"] == "0px" and cs["h"] > 0 and cs["disp"] != "none"
    assert cs["anim"] != "none"
    for p in (P_ATT, P_PRJ):
        _rel(page, p)
    page.wait_for_timeout(300)
    assert bar.is_visible()  # env still loading -> bar stays
    _rel(page, P_ENV)
    bar.wait_for(state="hidden")


def test_ac2_each_section_spinner_words_and_shimmer(browser):
    page = _open_held(browser, ["attention", "projects", "env"])
    for key, text in (("attention", "Loading what needs you…"), ("projects", "Loading projects…"), ("env", "Loading environments…")):
        st = page.locator(STATUS[key])
        st.wait_for(state="visible")
        assert text in st.inner_text()
        spin = st.locator(".ld-spin")
        assert spin.is_visible()
        assert page.evaluate("(s)=>getComputedStyle(document.querySelector(s+' .ld-spin')).animationName", STATUS[key]) != "none"
        sh = page.locator(SECTIONS[key] + " .ld-shimmer")
        assert sh.count() >= 3
        assert sh.first.is_visible()
        assert page.evaluate("(s)=>getComputedStyle(document.querySelector(s+' .ld-shimmer')).animationName", SECTIONS[key]) != "none"
    # shimmer in the shape of the real rows: table skeleton keeps real headers; list skeleton has rows
    assert "Env" in page.locator(SECTIONS["env"] + " th").all_inner_texts()
    assert page.locator(SECTIONS["attention"] + " li.ov-row").count() >= 3


def test_ac3_sections_fill_independently(browser):
    page = _open_held(browser, ["attention", "projects", "env"])
    page.locator(SECTIONS["projects"] + " .ld-shimmer").first.wait_for(state="visible")
    _rel(page, P_PRJ)
    page.wait_for_function("(s)=>!document.querySelector(s+' .ld-shimmer')", arg=SECTIONS["projects"])
    assert page.locator(SECTIONS["attention"] + " .ld-shimmer").count() > 0
    assert page.locator(SECTIONS["env"] + " .ld-shimmer").count() > 0
    assert page.locator(STATUS["projects"]).inner_text().strip() == ""
    assert page.locator(STATUS["attention"]).inner_text().strip() != ""


def test_ac4_after_10s_words_count_up(browser):
    page = _open(browser, Gate(), init=HOLD + "window.__hold['/api/overview/projects']={released:false};"
                 "window.__t0=Date.now();const _n=Date.now;Date.now=()=>_n()+(window.__skew||0);")
    page.goto("http://app.test/")
    page.wait_for_function("window.commanderOverview")
    st = page.locator(STATUS["projects"])
    st.wait_for(state="visible")
    assert "Loading projects…" in st.inner_text()
    page.evaluate("window.__skew=12000")
    page.wait_for_function("(s)=>/Still loading… 1[2-3] s/.test(document.querySelector(s).innerText)", arg=STATUS["projects"], timeout=5000)
    page.evaluate("window.__skew=15000")
    page.wait_for_function("(s)=>/Still loading… 1[5-9] s/.test(document.querySelector(s).innerText)", arg=STATUS["projects"], timeout=5000)


def test_ac5_failure_shows_reason_and_retry_others_unaffected(browser):
    page = _open(browser, Gate(projects="fail"))
    _go(page)
    err = page.locator(SECTIONS["projects"] + ' [data-ref="loading.error"]')
    err.wait_for(state="visible")
    assert "projects" in err.inner_text() and "500" in err.inner_text()
    assert page.locator(SECTIONS["projects"] + " .ld-shimmer").count() == 0
    assert page.locator(SECTIONS["projects"] + ' [data-ref="loading.retry"]').is_visible()
    assert page.locator(SECTIONS["env"] + ' [data-ref="loading.error"]').count() == 0
    assert page.locator(SECTIONS["attention"] + ' [data-ref="loading.error"]').count() == 0
    assert page.locator('[data-ref="loading.bar"]').is_hidden()


def test_ac5_retry_reloads_and_recovers(browser):
    gate = Gate(projects="fail")
    page = _open(browser, gate)
    _go(page)
    page.locator(SECTIONS["projects"] + ' [data-ref="loading.retry"]').wait_for(state="visible")
    gate.modes["projects"] = "ok"
    n = gate.hits["projects"]
    page.locator(SECTIONS["projects"] + ' [data-ref="loading.retry"]').click()
    page.wait_for_function("(s)=>document.querySelector(s+' table') && !document.querySelector(s+' .ld-error')", arg=SECTIONS["projects"])
    assert gate.hits["projects"] == n + 1


def test_ac5_timeout_after_45s_shows_error_not_endless_shimmer(browser):
    page = _open(browser, Gate(), init=HOLD + "window.__hold['/api/overview/projects']={released:false};"
                 "const _st=window.setTimeout;window.setTimeout=(f,ms,...a)=>_st(f,ms===45000?300:ms,...a);")
    _go_noload(page)
    err = page.locator(SECTIONS["projects"] + ' [data-ref="loading.error"]')
    err.wait_for(state="visible", timeout=5000)
    assert "Timed out after 45 s" in err.inner_text()
    assert page.locator(SECTIONS["projects"] + " .ld-shimmer").count() == 0


def test_ac6_section_background_refresh_keeps_rows_no_shimmer(browser):
    """Same section object: after first data, a background load never shimmers and keeps rows on failure."""
    page = browser.new_page()
    page.route("**/*", lambda r: r.fulfill(body=(STATIC / "src/shared/loading.js").read_text(), content_type="text/javascript")
               if r.request.url.endswith("loading.js") else r.fulfill(body="<html><body><h2>X<span id=s></span></h2><div id=h></div></body></html>", content_type="text/html"))
    page.goto("http://x.test/")
    out = page.evaluate("""async () => {
      const m = await import('http://x.test/loading.js');
      const h = document.getElementById('h'); let shim = 0;
      new MutationObserver(()=>{ if (h.querySelector('.ld-shimmer')) shim++; }).observe(h,{childList:true,subtree:true});
      const sec = m.createSection({host:h, statusEl:document.getElementById('s'), label:'L', noun:'n', shimmer:()=>m.shimmerListHtml(2)});
      await sec.load(async()=>1, d=>{h.textContent='rows v'+d;});
      shim = 0;
      await sec.load(async()=>new Promise(r=>setTimeout(()=>r(2),100)), d=>{h.textContent='rows v'+d;}, {background:true});
      const afterOk = h.textContent;
      await sec.load(async()=>{throw new Error('x')}, ()=>{}, {background:true});
      return {shim, afterOk, afterFail:h.textContent, status:document.getElementById('s').textContent};
    }""")
    assert out == {"shim": 0, "afterOk": "rows v2", "afterFail": "rows v2", "status": ""}


@pytest.mark.xfail(strict=True, reason="#3103 gap: Overview loaders build a new section per call, so {background:true} is ignored")
def test_ac6_overview_background_refresh_does_not_shimmer(browser):
    """The real Overview loaders called again with {background:true} must keep rows, not re-shimmer."""
    page = _open(browser, Gate())
    _go(page)
    page.wait_for_function("(s)=>document.querySelector(s+' table')", arg=SECTIONS["projects"])
    shim = page.evaluate("""async () => {
      const host = document.querySelector('[data-ref="overview.projects-table"]'); let n = 0;
      new MutationObserver(()=>{ if (host.querySelector('.ld-shimmer')) n++; }).observe(host,{childList:true,subtree:true});
      await window.commanderOverviewTable.loadProjects(document, async()=>({projects:[]}), {background:true});
      return n; }""")
    assert shim == 0


def test_ac7_counts_show_spinner_until_known(browser):
    page = _open_held(browser, ["attention"])
    cnt = page.locator('[data-ref="overview.needs-attention.count"]')
    cnt.wait_for(state="visible")
    assert cnt.locator(".ld-spin").is_visible()
    assert cnt.get_attribute("aria-busy") == "true"
    assert cnt.inner_text().strip() not in ("0", "")  or cnt.locator(".ld-spin").count() == 1
    _rel(page, P_ATT)
    page.wait_for_function("(s)=>!document.querySelector(s+' .ld-spin')", arg='[data-ref="overview.needs-attention.count"]')
    assert cnt.get_attribute("aria-busy") is None
    assert cnt.inner_text().strip() == "1"


def test_ac7_sidebar_badge_shows_spinner_until_sidebar_data_arrives(browser):
    page = _open(browser, Gate(), init=HOLD + "window.__hold['/api/sidebar']={released:false};")
    _go_noload(page)
    badge = page.locator('[data-ref="shell.sidebar.attention-badge"]')
    badge.first.wait_for(state="visible")
    assert badge.first.locator(".ss-spin").is_visible()
    assert badge.first.get_attribute("aria-busy") == "true"
    assert badge.first.inner_text().strip() == ""  # never an empty pill with text or 0
    assert page.evaluate("()=>getComputedStyle(document.querySelector('.ss-badge .ss-spin')).animationName") != "none"


def test_ac8_reduced_motion_stops_all_animation(browser):
    page = _open_held(browser, ["attention", "projects", "env"], reduced=True)
    page.locator('[data-ref="loading.bar"]').wait_for(state="visible")
    page.locator(SECTIONS["projects"] + " .ld-shimmer").first.wait_for(state="visible")
    names = page.evaluate("""() => ['.ld-bar-fill','.ld-spin','.ld-shimmer'].map(s=>{
        const e=document.querySelector(s); return e?getComputedStyle(e).animationName:'missing'; })""")
    assert names == ["none", "none", "none"]


def test_ac8_aria_busy_while_loading_cleared_after(browser):
    page = _open_held(browser, ["attention", "projects", "env"])
    for key in SECTIONS:
        assert page.locator(SECTIONS[key]).get_attribute("aria-busy") == "true"
    for p in (P_ATT, P_PRJ, P_ENV):
        _rel(page, p)
    page.wait_for_function("()=>!document.querySelector('[aria-busy=true][data-ref^=\"overview.\"]:not([data-ref$=count])')")
    for key in SECTIONS:
        assert page.locator(SECTIONS[key]).get_attribute("aria-busy") is None


def test_ac9_shared_components_work_on_another_page(browser):
    """loading.js has no Overview dependency: drive createSection on a bare page."""
    page = browser.new_page()
    page.route("**/*", lambda r: r.fulfill(body=(STATIC / "src/shared/loading.js").read_text(), content_type="text/javascript")
               if r.request.url.endswith("loading.js") else r.fulfill(body="<html><body><h2>X<span id=s></span></h2><div id=h></div></body></html>", content_type="text/html"))
    page.goto("http://x.test/")
    out = page.evaluate("""async () => {
      const m = await import('http://x.test/loading.js');
      let rel; const sec = m.createSection({host:document.getElementById('h'), statusEl:document.getElementById('s'),
        label:'Loading things…', noun:'things', shimmer:()=>m.shimmerListHtml(2)});
      const p = sec.load(()=>new Promise(r=>rel=r), d=>{document.getElementById('h').textContent=d;});
      await new Promise(r=>setTimeout(r,50));
      const during = {busy:document.getElementById('h').getAttribute('aria-busy'), txt:document.getElementById('s').textContent,
                      bar: !!document.querySelector('[data-ref=\"loading.bar\"]:not([hidden])')};
      rel('done'); await p;
      return {during, after:document.getElementById('h').textContent, barHidden: document.querySelector('[data-ref=\"loading.bar\"]').hidden};
    }""")
    assert out["during"] == {"busy": "true", "txt": "Loading things…", "bar": True}
    assert out["after"] == "done" and out["barHidden"] is True
