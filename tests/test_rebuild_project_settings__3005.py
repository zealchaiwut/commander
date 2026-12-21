"""#3005 — project Settings rebuilt: identity first, 20% suggestion rule, Maintenance last."""
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402


class _Cards(HTMLParser):
    """Collect proj-settings-card elements within #pane-settings, in order."""
    def __init__(self):
        super().__init__()
        self.in_pane = False
        self.cards = []  # {"id","title","ids","onclicks"}
        self._cur = None
        self._cur_depth = 0
        self._title = False
        self._depth = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        void = tag in ("br", "img", "input", "meta", "link", "hr")
        if a.get("id") == "pane-settings":
            self.in_pane = True
        if not self.in_pane:
            return
        if "proj-settings-card" in a.get("class", "").split() and self._cur is None:
            self._cur = {"id": a.get("id", ""), "title": "", "ids": set(), "onclicks": set()}
            self._cur_depth = 0
            self.cards.append(self._cur)
        if self._cur is not None:
            if a.get("id"):
                self._cur["ids"].add(a["id"])
            if a.get("onclick"):
                self._cur["onclicks"].add(a["onclick"])
            if "proj-settings-card-title" in a.get("class", "").split():
                self._title = True
            if not void:
                self._cur_depth += 1

    def handle_data(self, data):
        if self._title and self._cur is not None:
            self._cur["title"] += data

    def handle_endtag(self, tag):
        if self._cur is not None:
            self._title = False
            self._cur_depth -= 1
            if self._cur_depth <= 0:
                self._cur = None


def _cards():
    r = TestClient(server.app).get("/project/commander/sprint-mgmt")
    assert r.status_code == 200
    p = _Cards()
    p.feed(r.text)
    return p.cards


def test_ac1_identity_is_first_card():
    c = _cards()[0]
    assert c["title"].strip() == "Project"
    assert {"ps-display-name", "ps-icon-grid", "ps-color-grid", "ps-tracked-toggle"} <= c["ids"]


def test_ac2_suggestion_threshold_helper():
    r = subprocess.run(["node", "--test", "tests/frontend/estimation-suggest-3005.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr


def test_ac3_maintenance_card_last_with_cleanup_tools():
    cards = _cards()
    # The pre-existing "Danger zone" (delete project) card is not a settings/cleanup card;
    # Maintenance must be the last card before it.
    if cards[-1]["title"].strip() == "Danger zone":
        cards = cards[:-1]
    last = cards[-1]
    assert last["title"].strip() == "Maintenance"
    assert last["id"] == "ps-sprint-cleanup-card"
    for bid in ("ps-cleanup-preview-btn", "ps-tests-preview-btn", "ps-stale-scan-btn",
                "ps-stale-prune-btn", "ps-cleanup-pane-confirm"):
        assert bid in last["ids"], bid
    handlers = " ".join(last["onclicks"])
    for fn in ("sprintCleanupPreview", "testFilesCleanupPreview", "psStaleBranchesScan",
               "psPruneMergedBranches"):
        assert fn in handlers
    # no cleanup tools left elsewhere
    for c in cards[:-1]:
        assert "ps-cleanup-preview-btn" not in c["ids"]


def test_ac3_cleanup_handlers_still_exported_to_window():
    script = (
        "import('./apps/dashboard/static/src/settings/cleanup.js').then(m=>{"
        "for (const k of ['sprintCleanupPreview','testFilesCleanupPreview','psStaleBranchesScan',"
        "'psPruneMergedBranches','_psCleanupPaneClose','_psCleanupPaneConfirm'])"
        "{ if (typeof m[k] !== 'function') { console.error('missing '+k); process.exit(1);} }})"
        ".catch(e=>{console.error(e);process.exit(2)})"
    )
    r = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
