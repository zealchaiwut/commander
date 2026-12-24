"""#3085 phone Plan lists drafts and runs them. In-process only: TestClient and page.route (no live HTTP)."""
import json
import mimetypes
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

STATIC = Path(__file__).resolve().parent.parent / "apps/dashboard/static"
PROJECTS = [{"repo": "o/perf-coach"}, {"repo": "o/lookout"}, {"repo": "o/viral-radar"}]


# ---- AC2: /api/board with a short or unknown name -------------------------------------------
@pytest.fixture
def client():
    from server import app
    return TestClient(app)


def test_board_unknown_project_is_404_not_empty_200(client):
    with patch("projects.load_projects", return_value=PROJECTS):
        r = client.get("/api/board", params={"project": "nope"})
    assert r.status_code == 404, r.text


def test_board_short_name_resolves_to_full_repo(client):
    seen = {}

    def fake_repo(p):
        seen["repo"] = p
        raise RuntimeError("stop here")

    with patch("projects.load_projects", return_value=PROJECTS), \
            patch("routers.sprint_dispatch.github_client.get_repo_for_operation", side_effect=fake_repo):
        client.get("/api/board", params={"project": "perf-coach"})
    assert seen["repo"] == "o/perf-coach"


# ---- browser tests (AC1, 3, 4, 5) -----------------------------------------------------------
sync_api = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:  # pinned build missing on this host: use any installed headless shell
            import glob
            exe = sorted(glob.glob(str(Path.home() / "Library/Caches/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell")))
            if not exe:
                pytest.skip("no chromium installed")
            b = p.chromium.launch(executable_path=exe[-1])
        yield b
        b.close()


def _readiness(ok_keys=(), failing=()):
    checks = [{"key": k, "ok": k not in failing, "text": f"{k} text"} for k in ("missing-ac", "unestimated", "collisions", "budget")]
    checks = [dict(c, text="Over budget (1h over 4h)") if c["key"] == "budget" and not c["ok"] else c for c in checks]
    return {"ready": not failing, "checks": checks, "estimate_hours": 1.5}


def _open(browser, slug, board_by_repo, rd_by_label, status_first_delay=False):
    page = browser.new_page(viewport={"width": 390, "height": 844})
    asked = []
    state = {"status_ok": not status_first_delay}

    def handle(route):
        url = route.request.url
        if not url.startswith("http://app.test"):
            return route.abort()
        path = url.split("http://app.test", 1)[-1]
        name, _, qs = path.partition("?")
        if name.startswith("/project/"):
            return route.fulfill(body=(STATIC / "project.html").read_text(), content_type="text/html")
        if name.startswith("/static/"):
            f = STATIC / name[len("/static/"):]
            if not f.is_file():
                return route.fulfill(status=404)
            return route.fulfill(body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0] or "text/plain")
        asked.append(path)
        from urllib.parse import parse_qs, unquote
        q = {k: v[0] for k, v in parse_qs(qs).items()}
        j = lambda o, s=200: route.fulfill(status=s, body=json.dumps(o), content_type="application/json")
        if name == "/api/status":
            return j({"projects": [{"project": p["repo"], "running": None} for p in PROJECTS]})
        if name == "/api/board":
            b = board_by_repo.get(q.get("project"))
            return j(b) if b is not None else j({"detail": "nf"}, 404)
        if name.startswith("/api/sprints/") and name.endswith("/preflight"):
            label = unquote(name.split("/")[3])
            return j({"sprint_readiness": rd_by_label[label]})
        return j({})

    page.route("**/*", handle)
    page.goto(f"http://app.test/project/{slug}/sprint-mgmt?view=plan", wait_until="domcontentloaded")
    return page, asked


def _card(label, n):
    return {"label": label, "goal": "", "tickets": [{"number": i, "title": f"T{i}", "labels": []} for i in range(1, n + 1)]}


BOARDS = {
    "o/perf-coach": {"sections": {"draft": [_card("sprint-7", 2), _card("sprint-8", 3), _card("sprint-9", 1)]}, "summaries": {}},
    "o/lookout": {"sections": {"draft": [_card("sprint-20", 4)]}, "summaries": {}},
}
RDS = {
    "sprint-7": _readiness(),                                # ready, no goal
    "sprint-8": _readiness(failing=("unestimated",)),        # blocked
    "sprint-9": _readiness(failing=("budget",)),             # over budget
    "sprint-20": _readiness(),
}


def _wait(page, sel, n=1):
    page.wait_for_function("([s,n]) => document.querySelectorAll(s).length >= n", arg=[sel, n], timeout=15000)


def _visible_tappable(page, sel):
    box = page.eval_on_selector(sel, """e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
      return {w: r.width, h: r.height, vis: s.visibility === 'visible' && s.display !== 'none', right: r.right}; }""")
    return box["vis"] and box["w"] >= 44 * 0.9 and box["h"] >= 40 and box["right"] <= 391


def test_board_requested_with_full_repo_name_after_projects_arrive(browser):
    page, asked = _open(browser, "perf-coach", BOARDS, RDS)
    _wait(page, '[data-ref^="m.plan-draft"]', 3)
    boards = [a for a in asked if a.startswith("/api/board")]
    assert boards and all("project=o%2Fperf-coach" in b for b in boards), boards
    page.close()


def test_status_poll_is_not_scoped_so_switcher_lists_every_project(browser):
    page, asked = _open(browser, "perf-coach", BOARDS, RDS)
    _wait(page, ".mp-proj", 3)
    assert [a for a in asked if a.startswith("/api/status")][0] == "/api/status"
    names = page.eval_on_selector_all(".mp-proj", "els => els.map(e => e.textContent.trim())")
    assert len(names) == 3
    assert all(_visible_tappable(page, f".mp-proj >> nth={i}") for i in range(3))
    page.close()


def test_drafts_listed_with_count_estimate_reason_and_run_states(browser):
    page, _ = _open(browser, "perf-coach", BOARDS, RDS)
    _wait(page, '[data-label="sprint-9"] [data-action="run"]:not([disabled])')
    _wait(page, '[data-label="sprint-8"] .mp-chip', 2)
    labels = page.eval_on_selector_all('[data-ref^="m.plan-draft"]', "els => els.map(e => e.dataset.label)")
    assert labels == ["sprint-7", "sprint-8", "sprint-9"]  # board (run) order
    # ready draft with no goal: active, visible Run button; count and estimate shown
    assert page.is_enabled('[data-label="sprint-7"] [data-action="run"]')
    assert _visible_tappable(page, '[data-label="sprint-7"] [data-action="run"]')
    t7 = page.inner_text('[data-label="sprint-7"]')
    assert "2 tickets · ~1h 30m" in t7 and "no goal" not in t7
    # not ready: reason shown, Run disabled
    t8 = page.inner_text('[data-label="sprint-8"]')
    assert "unestimated text" in t8 and "3 tickets" in t8
    assert page.is_disabled('[data-label="sprint-8"] [data-action="run"]')
    page.close()


def test_over_budget_shows_reason_and_runs_only_after_confirm(browser):
    page, _ = _open(browser, "perf-coach", BOARDS, RDS)
    sel = '[data-label="sprint-9"] [data-action="run"]'
    _wait(page, sel + ":not([disabled])")
    assert "Over budget" in page.inner_text('[data-label="sprint-9"]')
    page.evaluate("""() => { window.__opened = []; document.addEventListener('commander:open-dispatch', e => window.__opened.push(e.detail)); }""")
    page.click(sel)
    assert page.evaluate("window.__opened.length") == 0
    _wait(page, '[data-action="run-confirm"]')
    assert _visible_tappable(page, '[data-action="run-confirm"]')
    page.click('[data-action="run-confirm"]')
    page.wait_for_function("window.__opened.length === 1")
    assert page.evaluate("window.__opened[0]")["sprint"] == "sprint-9"
    page.close()


def test_ready_draft_runs_without_confirm(browser):
    page, _ = _open(browser, "perf-coach", BOARDS, RDS)
    sel = '[data-label="sprint-7"] [data-action="run"]'
    _wait(page, sel + ":not([disabled])")
    page.evaluate("""() => { window.__opened = []; document.addEventListener('commander:open-dispatch', e => window.__opened.push(e.detail)); }""")
    page.click(sel)
    page.wait_for_function("window.__opened.length === 1")
    assert page.evaluate("window.__opened[0].repo") == "o/perf-coach"
    page.close()


def test_switching_project_shows_the_other_projects_drafts(browser):
    page, asked = _open(browser, "perf-coach", BOARDS, RDS)
    _wait(page, '[data-label="sprint-7"]')
    page.click('.mp-proj[data-slug="lookout"]')
    _wait(page, '[data-label="sprint-20"]')
    assert page.locator('[data-label="sprint-7"]').count() == 0
    assert any("/api/board?project=o%2Flookout" in a for a in asked)
    page.close()
