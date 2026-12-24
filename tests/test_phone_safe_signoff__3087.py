"""#3087: phone sign-off is safe (confirm, never while running), merge/sign-off split, "13m 42s".
Real pages at 390px in chromium; every request answered in-process by page.route (no live HTTP)."""
import json
import mimetypes
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT), str(ROOT / "apps" / "dashboard")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

sync_api = pytest.importorskip("playwright.sync_api")
STATIC = ROOT / "apps/dashboard/static"
REPO = "o/perf-coach"
PROJECT = "owner/repo"


def _issue(n, labels):
    return {"number": n, "title": f"t{n}", "state": "open", "body": "## Acceptance Criteria\n- [ ] x",
            "labels": [{"name": x} for x in labels], "html_url": f"https://github.com/owner/repo/issues/{n}"}


ISSUES = [_issue(1, ["sprint-38", "UAT"]), _issue(2, ["sprint-42", "UAT"])]
ROWS = [{"label": s, "project": PROJECT, "state": "draft", "parent_label": None, "run_ingested_at": None}
        for s in ("sprint-38", "sprint-42")]


def _attention(live):
    from routers import overview
    import db
    import github_client as gc
    from services.sprint_manager import sprint_state
    with patch.object(gc, "cached_open_issues_with_body", lambda repo: list(ISSUES)), \
         patch.object(gc, "list_all_open_issues", lambda repo_name=None: list(ISSUES)), \
         patch.object(gc, "list_issues", lambda *a, **k: []), \
         patch.object(sprint_state, "running_sprints", lambda *a, **k: live), \
         patch.object(db, "list_sprints_lifecycle", lambda: ROWS):
        return overview._project_rows({"repo": PROJECT})


def test_ac2_api_does_not_offer_signoff_for_running_sprint():
    live = [{"project": PROJECT, "sprint_label": "sprint-42", "pid": 1, "source": "dispatch", "run_id": "r"}]
    rows = _attention(live)
    signoff = {r["sprint"] for r in rows if any(a["type"] == "sign_off" for a in r["actions"])}
    assert "sprint-42" not in signoff
    assert "sprint-38" in signoff  # the idle one is still offered


def test_ac2_api_offers_signoff_when_nothing_running():
    rows = _attention([])
    signoff = {r["sprint"] for r in rows if any(a["type"] == "sign_off" for a in r["actions"])}
    assert signoff == {"sprint-38", "sprint-42"}


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error:
            import glob
            exes = sorted(glob.glob(str(Path.home() / "Library/Caches/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell")))
            if not exes:
                pytest.skip("no chromium available")
            b = p.chromium.launch(executable_path=exes[-1])
        yield b
        b.close()


UAT_ROW = {"id": f"uat_waiting:{REPO}:sprint-38", "kind": "uat_waiting", "type": "uat", "project": "Perf Coach",
           "slug": "perf-coach", "repo": REPO, "sprint": "sprint-38", "ticket": None, "title": "sprint-38",
           "reason": "2 tickets waiting for sign-off", "href": "/x",
           "actions": [{"type": "sign_off", "label": "Sign off", "href": "/x"}]}
PREVIEW = {"count": 2, "issues": [{"number": 11, "title": "Closed one"}, {"number": 12, "title": "Closed two"}],
           "move_to_backlog": [{"number": 13, "title": "Leftover"}]}


def _open(browser, path, html, status=None, attention=None):
    page = browser.new_page(viewport={"width": 390, "height": 800}, has_touch=True)
    seen = []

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
        seen.append((route.request.method, name, route.request.post_data))
        j = lambda o: route.fulfill(body=json.dumps(o), content_type="application/json")
        if name == "/api/projects":
            return j({"projects": [{"repo": REPO, "name": "Perf Coach"}]})
        if name == "/api/overview/attention":
            done = any(x[1].endswith("/uat-signoff") for x in seen)
            return j({"rows": [] if done else (attention or [])})  # server stops offering it once signed off
        if name == "/api/status":
            return j(status or {"projects": []})
        if name.endswith("/uat-preview"):
            return j(PREVIEW)
        if name.endswith("/uat-signoff"):
            return j({"ok": True})
        return j({})

    page.add_init_script("try { localStorage.setItem('commander_api_token', 't'); } catch (e) {}")
    page.route("**/*", handle)
    page.goto("http://app.test" + path, wait_until="domcontentloaded")
    return page, seen


PROBE = """(sel) => { const el = document.querySelector(sel); if (!el) return {found: false};
  const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
  const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return {found: true, w: r.width, h: r.height, display: cs.display, vis: cs.visibility,
          hit: !!hit && (hit === el || el.contains(hit))}; }"""


def test_ac1_now_signoff_needs_confirm_and_lists_scope(browser):
    page, seen = _open(browser, "/", "overview.html", attention=[UAT_ROW])
    page.wait_for_selector('.mn-need[data-type="uat"] .mn-btn', state="visible", timeout=10000)
    btn = page.evaluate(PROBE, '.mn-need[data-type="uat"] .mn-btn')
    assert btn["w"] >= 40 and btn["h"] >= 40 and btn["hit"], btn
    page.tap('.mn-need[data-type="uat"] .mn-btn')
    page.wait_for_selector(".mn-confirm", state="visible", timeout=5000)
    shown = page.inner_text(".mn-confirm")
    assert "Will close 2" in shown and "#11" in shown and "#12" in shown
    assert "backlog" in shown.lower() and "#13" in shown
    assert not [s for s in seen if s[1].endswith("/uat-signoff")], "signed off without a confirm"
    page.tap('[data-uat="cancel"]')
    assert not [s for s in seen if s[1].endswith("/uat-signoff")]
    page.tap('.mn-need[data-type="uat"] .mn-btn')
    page.wait_for_selector('[data-uat="confirm"]', state="visible")
    page.tap('[data-uat="confirm"]')
    page.wait_for_function("() => !document.querySelector('.mn-need[data-type=\"uat\"]')", timeout=5000)
    posts = [s for s in seen if s[1].endswith("/uat-signoff")]
    assert len(posts) == 1 and posts[0][0] == "POST" and json.loads(posts[0][2])["project"] == REPO
    page.close()


def test_ac2_running_sprint_has_no_signoff_button_on_now(browser):
    status = {"projects": [{"project": REPO, "running": {"sprint": "sprint-38", "status": "running", "total": 2,
                                                        "done": 0, "failed": 0, "running": 1, "queued": 1}}]}
    page, _ = _open(browser, "/", "overview.html", status=status, attention=[])
    page.wait_for_selector(".mn-run", state="visible", timeout=10000)
    assert page.locator(".mn-need").count() == 0
    assert "sign off" not in page.inner_text("body").lower()
    page.close()


def _open_sheet(browser):
    page, seen = _open(browser, "/project/perf-coach/sprint-mgmt?view=plan", "project.html")
    page.wait_for_function("window.commanderDispatchSheet", timeout=10000)
    page.evaluate("() => window.commanderDispatchSheet.open({sprint:'sprint-5', repo:'%s', tickets:[]})" % REPO)
    page.wait_for_selector(".mds-root", state="attached")
    return page, seen


def test_ac3_two_choices_merge_on_signoff_off_and_visible(browser):
    page, _ = _open_sheet(browser)
    shown = page.inner_text(".mds-root")
    assert "Merge into develop when green" in shown and "Also sign off UAT without me" in shown
    assert "Merge + sign off when green" not in shown
    assert page.is_checked('input[name="mds-merge"]') and not page.is_checked('input[name="mds-signoff"]')
    for sel in ('[data-ref="m.dispatch-merge"]', '[data-ref="m.dispatch-signoff"]'):
        got = page.evaluate(PROBE, sel)
        assert got["h"] >= 40 and got["display"] != "none" and got["vis"] == "visible" and got["hit"], got
    page.close()


def test_ac3_dispatch_body_reflects_choices(browser):
    page, seen = _open_sheet(browser)
    page.evaluate("() => { window.__r = null; }")
    page.tap('[data-act="dispatch"]')
    page.wait_for_function("() => true")
    page.wait_for_timeout(500)
    body = json.loads([s for s in seen if s[1].endswith("/dispatch")][-1][2])
    assert body["merge"] is True and body["signoff"] is False
    page.close()
    page, seen = _open_sheet(browser)
    page.tap('input[name="mds-signoff"]')
    page.tap('[data-act="dispatch"]')
    page.wait_for_timeout(500)
    body = json.loads([s for s in seen if s[1].endswith("/dispatch")][-1][2])
    assert body["merge"] is True and body["signoff"] is True
    page.close()
    page, seen = _open_sheet(browser)
    page.tap('input[name="mds-signoff"]')
    page.tap('input[name="mds-merge"]')  # merge off forces sign off off
    assert not page.is_checked('input[name="mds-signoff"]')
    page.tap('[data-act="dispatch"]')
    page.wait_for_timeout(500)
    body = json.loads([s for s in seen if s[1].endswith("/dispatch")][-1][2])
    assert body["merge"] is False and body["signoff"] is False
    page.close()


def test_ac3_server_merge_off_never_merges_or_signs_off():
    from routers import sprints
    body = sprints.SprintDispatchBody(all=True, repo=PROJECT, signoff=True, merge=False)
    with patch("project_resolver.resolve_project_repo", lambda p: p):
        ops = sprints._ops_for(PROJECT, body)
    assert ops.complete("sprint-1", False) == {"ok": True, "merged": 0}
    assert ops.complete("sprint-1", True) == {"ok": True, "merged": 0}


def test_ac4_elapsed_reads_minutes_and_seconds(browser):
    status = {"projects": [{"project": REPO, "running": {"sprint": "sprint-9", "status": "running", "total": 3,
              "done": 1, "failed": 0, "running": 1, "queued": 1, "current_issue": 3075,
              "current_step": "tester", "step_elapsed": 822}}]}
    page, _ = _open(browser, "/", "overview.html", status=status)
    page.wait_for_selector(".mn-run", state="visible", timeout=10000)
    shown = page.inner_text(".mn-run")
    assert "#3075 tester · 13m 42s" in shown, shown
    assert "822" not in shown
    got = page.evaluate("() => [45, 822, 3700, 0].map(window.commanderMobileNow.fmtDur)")
    assert got == ["45s", "13m 42s", "1h 1m", "0s"]
    page.close()
