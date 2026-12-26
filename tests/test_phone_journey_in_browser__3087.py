"""#3087 AC5: one end-to-end phone journey at 390px against a stateful in-process dry-run dispatcher.
Open Now, Plan, choose a draft, run it, see it running, retry a failed ticket, sign off.
Every request is answered by page.route (no live HTTP)."""
import json
import mimetypes
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
STATIC = Path(__file__).resolve().parent.parent / "apps/dashboard/static"
REPO = "o/perf-coach"
LABEL = "sprint-7"
TICKETS = [{"number": 11, "title": "First", "labels": [{"name": "sprint-7"}, {"name": "backlog"}], "state": "open"},
           {"number": 12, "title": "Second", "labels": [{"name": "sprint-7"}, {"name": "backlog"}], "state": "open"}]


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


class DryDispatcher:
    """Stateful stand-in for the server: draft -> running (one ticket fails) -> retried -> finished (UAT)."""

    def __init__(self):
        self.phase = "draft"  # draft | running | failed | retried | uat | signed
        self.calls = []

    def run(self):
        st = {"draft": [], "running": ["running", "queued"], "failed": ["done", "failed"],
              "retried": ["done", "running"], "uat": ["done", "done"], "signed": ["done", "done"]}[self.phase]
        return {"run_id": "r1", "sprint_label": LABEL, "repo": REPO, "status": "running" if self.phase in ("running", "failed", "retried") else "completed", "kind": "overnight", "started_by": "ui",
                "started_at": "2026-01-01T00:00:00Z", "current_issue": 11 if self.phase in ("running", "retried") else None,
                "current_step": "coder" if self.phase in ("running", "retried") else None,
                "ticket_statuses": [{"issue": t["number"], "status": s} for t, s in zip(TICKETS, st)],
                "ticket_titles": {"11": "First", "12": "Second"}, "ticket_failures": {"12": "tester · assertion"}}

    def status(self):
        if self.phase in ("running", "failed", "retried"):
            return {"projects": [{"project": REPO, "running": {"sprint": LABEL, "label": LABEL, "run_id": "r1", "status": "running",
                    "total": 2, "done": 0, "failed": 0, "running": 1, "queued": 1, "current_issue": 11,
                    "current_step": "coder", "step_elapsed": 822}}]}
        return {"projects": [{"project": REPO}]}

    def attention(self):
        if self.phase == "uat":
            return {"rows": [{"id": "uat_waiting:%s:%s" % (REPO, LABEL), "kind": "uat_waiting", "type": "uat", "project": "Perf Coach",
                              "slug": "perf-coach", "repo": REPO, "sprint": LABEL, "ticket": None, "title": LABEL,
                              "reason": "2 tickets waiting for sign-off", "href": "/x",
                              "actions": [{"type": "sign_off", "label": "Sign off", "href": "/x"}]}]}
        return {"rows": []}


def _page(browser, disp):
    page = browser.new_page(viewport={"width": 390, "height": 844}, has_touch=True)
    page.add_init_script("try { localStorage.setItem('commander_api_token', 't'); } catch (e) {}")

    def handle(route):
        url = route.request.url
        if not url.startswith("http://app.test"):
            return route.abort()
        p = url.split("http://app.test", 1)[1]
        name, method = p.split("?")[0], route.request.method
        if name.startswith("/static/"):
            f = STATIC / name[len("/static/"):]
            if not f.is_file():
                return route.fulfill(status=404)
            return route.fulfill(body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0] or "text/plain")
        if name == "/" :
            return route.fulfill(body=(STATIC / "overview.html").read_text(), content_type="text/html")
        if name.startswith("/project/"):
            return route.fulfill(body=(STATIC / "project.html").read_text(), content_type="text/html")
        disp.calls.append((method, name, route.request.post_data))
        j = lambda o, s=200: route.fulfill(status=s, body=json.dumps(o), content_type="application/json")
        if name == "/api/projects":
            return j({"projects": [{"repo": REPO, "name": "Perf Coach"}]})
        if name == "/api/status":
            return j(disp.status())
        if name == "/api/overview/attention":
            return j(disp.attention())
        if name == "/api/board":
            sec = {"draft": [{"label": LABEL, "tickets": TICKETS}] if disp.phase == "draft" else []}
            return j({"sections": sec, "summaries": {}})
        if name.endswith("/preflight"):
            return j({"sprint_readiness": {"ready": True, "checks": [], "ticket_count": 2, "estimate_minutes": 30}})
        if name.endswith("/dispatch") and method == "POST":
            disp.phase = "running"
            return j({"queue_id": "q1", "sprint_label": LABEL, "mode": "overnight", "status": "started", "merge": True, "signoff": False})
        if name == "/api/sprints/dispatch/r1":
            return j(disp.run())
        if "/api/sprints/dispatch/r1/log" in name:
            return route.fulfill(body="coding…\n", content_type="text/plain")
        if name.endswith("/retry-child"):
            disp.phase = "retried"
            return j({"ok": True})
        if name.endswith("/uat-preview"):
            return j({"count": 2, "issues": [{"number": 11, "title": "First"}, {"number": 12, "title": "Second"}], "move_to_backlog": []})
        if name.endswith("/uat-signoff"):
            disp.phase = "signed"
            return j({"ok": True})
        return j({})

    page.route("**/*", handle)
    return page


def test_whole_journey_at_390px(browser):
    disp = DryDispatcher()
    page = _page(browser, disp)

    # 1. Now opens, nothing running, nothing needs me.
    page.goto("http://app.test/", wait_until="domcontentloaded")
    page.wait_for_selector('[data-ref="overview.root"]', state="attached", timeout=10000)
    assert page.evaluate("document.documentElement.scrollWidth <= 390 + 1")

    # 2. Plan: the draft is there and ready.
    page.goto("http://app.test/project/perf-coach/sprint-mgmt?view=plan", wait_until="domcontentloaded")
    page.wait_for_selector('[data-ref="m.plan-draft-ready"]', state="visible", timeout=15000)

    # 3. Choose the draft and run it through the dispatch sheet.
    page.tap('[data-ref="m.plan-draft-ready"] [data-action="run"]')
    page.wait_for_selector('.mds-root [data-act="dispatch"]', state="visible")
    page.tap('.mds-root [data-act="dispatch"]')
    page.wait_for_function("() => !document.querySelector('.mds-root')", timeout=10000)
    disp_post = [c for c in disp.calls if c[1].endswith("/dispatch") and c[0] == "POST"]
    assert len(disp_post) == 1
    sent = json.loads(disp_post[0][2])
    assert sent["merge"] is True and sent["signoff"] is False  # safe defaults

    # 4. Now shows it running, with elapsed time in minutes and seconds.
    page.goto("http://app.test/", wait_until="domcontentloaded")
    page.wait_for_selector(".mn-run", state="visible", timeout=10000)
    assert "13m 42s" in page.inner_text(".mn-run")
    assert page.locator(".mn-need").count() == 0  # no sign-off offered while it runs

    # 5. The run view shows the run; a ticket fails and I retry it from the sheet.
    disp.phase = "failed"
    page.goto("http://app.test/project/perf-coach?view=run", wait_until="domcontentloaded")
    page.wait_for_selector('[data-ref="m.run-failed-row"]', state="visible", timeout=15000)
    page.tap('[data-ref="m.run-failed-row"]')
    page.wait_for_selector('.mrs-root [data-act="retry"]', state="visible")
    page.tap('.mrs-root [data-act="retry"]')
    page.wait_for_function("() => !document.querySelector('.mrs-root')", timeout=10000)
    assert any(c[1].endswith("/retry-child") and c[0] == "POST" for c in disp.calls)
    assert disp.phase == "retried"

    # 6. The run finishes green; Now offers sign off, with a confirm.
    disp.phase = "uat"
    page.goto("http://app.test/", wait_until="domcontentloaded")
    page.wait_for_selector('.mn-need[data-type="uat"] .mn-btn', state="visible", timeout=10000)
    page.tap('.mn-need[data-type="uat"] .mn-btn')
    page.wait_for_selector('[data-uat="confirm"]', state="visible")
    assert not [c for c in disp.calls if c[1].endswith("/uat-signoff")]
    page.tap('[data-uat="confirm"]')
    page.wait_for_function("() => !document.querySelector('.mn-need[data-type=\"uat\"]')", timeout=10000)
    assert disp.phase == "signed"
    page.close()
