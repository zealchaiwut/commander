import test from "node:test";
import assert from "node:assert/strict";
import * as fd from "../../apps/dashboard/static/src/sprint-board/failure-drawer.js";

const resp = (s, j) => ({ ok: s < 400, status: s, json: async () => j });
function fakeDoc() {
  const root = { id: "fd-root", innerHTML: "", querySelector: () => null };
  const listeners = {};
  return { root, listeners, getElementById: () => root, createElement: () => root,
    body: { appendChild() {} }, addEventListener(t, f) { (listeners[t] ||= []).push(f); } };
}
const REASON = "gate coder-no-test-edits failed\nFAILED tests/test_a.py::test_x - assert 1 == 2\nFix applied, all 11 tests now pass";

test("test_failure_drawer__header_title_and_failed_at_tester", () => {
  const steps = [{ name: "coder", state: "ok", duration: 840 }, { name: "tester", state: "failed" }];
  const h = fd.drawerHtml({ issue: 2290, sprint: "sprint-1025", title: "My ticket title", steps, reason: "x" });
  assert.match(h, /Failed at tester/);
  assert.ok(h.includes("My ticket title") && h.includes("#2290") && h.includes("sprint-1025"));
});

test("test_failure_drawer__no_run_records_hides_steps", () => {
  const h = fd.drawerHtml({ issue: 1, sprint: "sprint-1", steps: null });
  assert.ok(!h.includes("STEPS"));
  assert.equal((h.match(/No run record was kept/g) || []).length, 1);
});

test("test_failure_drawer__chips_list_before_collapsed_agent_output", () => {
  const h = fd.drawerHtml({ issue: 1, sprint: "sprint-1", reason: REASON });
  const chip = h.indexOf('class="fd-chip">coder-no-test-edits');
  const item = h.indexOf("tests/test_a.py::test_x</li>");
  const det = h.indexOf('<details class="fd-agent-output">');
  assert.ok(chip > 0 && item > chip && det > item);
  assert.ok(!/<details[^>]*\sopen/.test(h));
  assert.ok(h.slice(det).includes("Fix applied"));
  assert.ok(!h.slice(0, det).includes("Fix applied"));
});

test("test_failure_drawer__log_click_opens_in_drawer_without_navigation", async () => {
  const urls = [];
  const f = async (u) => { urls.push(u); return resp(200, u.includes("/runs") ? [] : { found: true, tail: "LOGLINE" }); };
  const doc = fakeDoc();
  const loc = { href: "http://x/history" };
  const g = globalThis; const prevLoc = g.location; g.location = loc;
  try {
    fd.failureDrawerInit(doc, f);
    let prevented = false;
    const link = { dataset: { fdLog: "7", fdSprint: "sprint-9", fdProject: "o/r", fdTitle: "T", fdReason: "r" } };
    const target = { closest: (s) => (s === "[data-fd-log]" ? link : null) };
    doc.listeners.click[0]({ target, preventDefault() { prevented = true; } });
    await new Promise((r) => setTimeout(r, 20));
    assert.ok(prevented);
    assert.equal(loc.href, "http://x/history");
    assert.ok(doc.root.innerHTML.includes("history.failure-drawer"));
    assert.ok(doc.root.innerHTML.includes("LOGLINE"));
    assert.ok(urls.some((u) => u.includes("/issue/7/log")));
  } finally { g.location = prevLoc; }
});
