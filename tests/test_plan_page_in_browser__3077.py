"""The real project page in a real browser (#3075, #3077). Every request is answered
in-process by page.route, so there is no live HTTP. Needs playwright; skipped without it."""
import json
import mimetypes
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
STATIC = Path(__file__).resolve().parent.parent / "apps/dashboard/static"
REPO = "o/perf-coach"
TICKETS = [{"number": n, "title": f"Ticket {n}", "labels": [], "state": "open"} for n in range(1, 21)]


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def _open(browser, width, answer_home=False):
    page = browser.new_page(viewport={"width": width, "height": 900})
    asked = []

    def handle(route):
        path = route.request.url.split("http://app.test", 1)[-1]
        name = path.split("?")[0]
        if not route.request.url.startswith("http://app.test"):
            return route.abort()
        if name.startswith("/project/"):
            return route.fulfill(body=(STATIC / "project.html").read_text(), content_type="text/html")
        if name.startswith("/static/"):
            f = STATIC / name[len("/static/"):]
            if not f.is_file():
                return route.fulfill(status=404)
            return route.fulfill(body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0] or "text/plain")
        asked.append(path)
        if name == "/api/home" and not answer_home:
            return None  # never answered
        if name == "/api/projects":
            return route.fulfill(body=json.dumps({"projects": [{"repo": REPO, "name": "Perf Coach"}]}), content_type="application/json")
        return route.fulfill(body="{}", content_type="application/json")

    page.route("**/*", handle)
    page.goto("http://app.test/project/perf-coach/sprint-mgmt?view=plan", wait_until="domcontentloaded")
    return page, asked


def test_board_is_requested_while_home_never_answers(browser):
    page, asked = _open(browser, 1440)
    for _ in range(100):
        if any(REPO.replace("/", "%2F") in u or REPO in u for u in asked):
            break
        page.wait_for_timeout(100)
    assert any("/api/home" in u for u in asked)
    assert any(REPO.replace("/", "%2F") in u or REPO in u for u in asked), asked
    page.close()


@pytest.mark.parametrize("width", [1180, 1440])
def test_size_filter_stays_on_one_row_inside_the_card(browser, width):
    page, _ = _open(browser, width)
    page.wait_for_selector("#smgmt-subview-board.show", state="attached", timeout=10000)
    got = page.evaluate("""async (tickets) => {
      const B = await import('/static/src/sprint-board/plan-backlog.js');
      const side = document.createElement('div'); side.className = 'plan-split-side';
      const split = document.createElement('div'); split.style.display = 'flex';
      split.innerHTML = '<div style="flex:1"></div>'; split.append(side);
      side.innerHTML = B.planBacklogFiltersHtml({filter: 'all', size: '', tickets, search: ''});
      document.querySelector('#smgmt-subview-board').prepend(split);
      const s = side.querySelector('.plan-bl-size'), r = s.getBoundingClientRect(), c = side.getBoundingClientRect();
      const row = [...s.parentElement.children].map((e) => e.getBoundingClientRect()).filter((b) => b.width);
      return { visible: r.width > 0 && getComputedStyle(s).visibility === 'visible', text: s.selectedOptions[0].text,
        clipped: s.scrollWidth > s.clientWidth + 1, right: r.right, card: c.right, tops: row.map((b) => Math.round(b.top + b.height / 2)) };
    }""", TICKETS)
    assert got["visible"] and got["text"] == "Size" and not got["clipped"], got
    assert got["right"] <= got["card"], got
    assert max(got["tops"]) - min(got["tops"]) <= 2, got
    page.close()


def test_first_plan_card_sits_20px_below_the_tab_bar(browser):
    page, _ = _open(browser, 1440)
    page.wait_for_selector("#smgmt-subview-board.show", state="attached", timeout=10000)
    assert page.eval_on_selector("#smgmt-subview-board", "e => getComputedStyle(e).paddingTop") == "20px"
    page.close()
