// Behavioural tests for issue #2942 (mobile Plan screen, read-mostly half).
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const api = require(new URL("../../apps/dashboard/static/mobile-plan.js", import.meta.url).pathname);

const status = (running) => ({ projects: [
  { project: "o/alpha", running: running || null },
  { project: "o/beta-app", running: null } ] });
const card = (label, over = {}) => ({ label, goal: "g", tickets: [{ number: 1, title: "T1", labels: [{ name: "size-M" }] }],
  mini_rail: { unestimated: [] }, estimate_hours: 0.5, ...over });
const board = () => ({ sections: { ready_to_merge: [card("sprint-3")], draft: [card("sprint-5"), card("sprint-6", { goal: "" })],
  needs_rework: [card("sprint-2", { tickets: [{ number: 9, title: "x", labels: [{ name: "needs-rework" }] }] })] }, summaries: { "sprint-3": { pr_number: 77 } } });

// sprint_readiness as the preflight endpoint returns it (#3085).
const READY = { ready: true, checks: [{ key: "tickets", ok: true, text: "tickets" }] };
const NOT_READY = { ready: false, checks: [{ key: "estimates", ok: false, text: "1 not estimated" }] };

test("AC blocks render with data-ref citations", () => {
  const h = api.bodyHtml("alpha", status({ label: "sprint-4", done: 1, total: 4 }), board(), { "sprint-5": READY, "sprint-6": NOT_READY });
  for (const r of ["m.plan-running", "m.plan-merge", "m.plan-draft-ready", "m.plan-draft-not-ready", "m.plan-retry"])
    assert.ok(h.includes(`data-ref="${r}"`), r);
  assert.ok(api.switcherHtml(api.projectChips(status(), "alpha")).includes('data-ref="m.project-switcher"'));
  assert.match(h, /PR #77/);
});

test("AC project chips: one per project, active marked", () => {
  const chips = api.projectChips(status(), "beta-app");
  assert.deepEqual(chips.map(c => c.slug), ["alpha", "beta-app"]);
  assert.deepEqual(chips.map(c => c.on), [false, true]);
  assert.match(api.switcherHtml(chips), /aria-pressed="true"/);
});

test("AC running row shows progress and links to Run screen", () => {
  const h = api.runningHtml({ label: "sprint-4", done: 1, failed: 0, total: 4 }, "alpha");
  assert.match(h, /href="\/project\/alpha\/sprint-mgmt\?view=run"/);
  assert.match(h, /width:25%/); assert.match(h, /1\/4/);
  assert.equal(api.runningHtml(null, "alpha"), "");
});

test("AC draft readiness: ready gets enabled Run, not-ready gets Fix + disabled Run", () => {
  assert.equal(api.draftReadiness(card("a"), READY).ready, true);
  assert.equal(api.draftReadiness(card("a", { goal: "" }), READY).ready, true); // a missing goal never blocks Run
  assert.deepEqual(api.draftReadiness(card("a"), NOT_READY).issues, ["1 not estimated"]);
  assert.equal(api.draftReadiness(card("a")).canRun, false); // still checking
  const ready = api.draftHtml(card("sprint-5"), READY);
  assert.match(ready, /data-action="run" data-label="sprint-5"/); assert.ok(!/data-action="run" disabled/.test(ready));
  const nr = api.draftHtml(card("sprint-6"), NOT_READY);
  assert.match(nr, /data-action="fix"/); assert.match(nr, /data-action="run" disabled/);
});

test("AC no drag and drop affordances in rendered output", () => {
  const h = api.bodyHtml("alpha", status(), board());
  assert.ok(!/draggable|data-drag|drag-handle|data-action="reorder"/i.test(h));
});

test("AC tap targets >= 44px in CSS", () => {
  for (const sel of [".mp-proj", ".mp-btn", ".mp-trow", ".mp-link"]) {
    const m = new RegExp(sel.replace(".", "\\.") + "\\{[^}]*min-height:44px").exec(api.CSS);
    assert.ok(m, sel);
  }
  assert.match(api.CSS, /overflow-x:hidden/);
});

function el() {
  return { _html: "", cls: "", children: [], q: {}, listeners: {}, classList: { add() {} },
    set innerHTML(v) { this._html = v; }, get innerHTML() { return this._html; },
    setAttribute() {}, appendChild(c) { this.children.push(c); }, addEventListener(t, f) { this.listeners[t] = f; },
    querySelector(s) { return this.q[s] ||= el(); } };
}
function setup({ withSheet = false } = {}) {
  const urls = []; let sub, starts = 0, polls = 0;
  const events = [], opened = [], pushes = [];
  const doc = { head: el(), body: el(), createElement: el, addEventListener() {}, dispatchEvent: e => events.push(e), querySelector: () => null };
  const win = { location: { pathname: "/project/alpha", search: "?view=plan" }, history: { pushState: (...a) => pushes.push(a) },
    CustomEvent: class { constructor(t, o) { this.type = t; this.detail = o.detail; } },
    setInterval() { polls++; return 1; }, fetch: () => { throw new Error("live http"); },
    commanderStatus: { subscribe: f => { sub = f; }, start() { starts++; },
      limitedFetch: (u) => { urls.push(u); return Promise.resolve({ ok: true, json: () => Promise.resolve(board()) }); } } };
  if (withSheet) win.commanderDispatchSheet = { open: c => opened.push(c) };
  const host = api.mount(doc, win);
  return { host, urls, sub: s => sub(s), events, opened, pushes, polls: () => polls, win };
}
const boards = (s) => s.urls.filter(u => u.startsWith("/api/board?")); // drafts also ask for readiness
const tick = () => new Promise(r => setTimeout(r, 0));
const click = (host, attrs) => host.listeners.click({ target: { closest: () => ({ hasAttribute: k => k in attrs, getAttribute: k => attrs[k], disabled: false }) } });

test("AC switching project reloads Plan content for that project", async () => {
  const s = setup(); s.sub(status()); await tick();
  assert.equal(boards(s).at(-1), "/api/board?project=" + encodeURIComponent("o/alpha"));
  const before = boards(s).length;
  click(s.host, { "data-slug": "beta-app" }); await tick();
  assert.equal(boards(s).length, before + 1);
  assert.equal(boards(s).at(-1), "/api/board?project=" + encodeURIComponent("o/beta-app"));
  assert.match(s.pushes[0][2], /\/project\/beta-app\/sprint-mgmt\?view=plan/);
});

test("AC no new polling loop; uses shared poller", async () => {
  const s = setup(); s.sub(status({ label: "sprint-4", status: "running", done: 0, total: 2 })); await tick();
  assert.equal(s.polls(), 0);
});

test("AC Run button emits open-dispatch event (and opens sheet when present)", async () => {
  const s = setup({ withSheet: true }); s.sub(status()); await tick();
  click(s.host, { "data-action": "run", "data-label": "sprint-5" });
  assert.equal(s.events.length, 1);
  assert.equal(s.events[0].type, "commander:open-dispatch");
  assert.equal(s.events[0].detail.sprint, "sprint-5");
  assert.deepEqual(s.events[0].detail.tickets, [1]);
  assert.equal(s.opened.length, 1);
});

test("AC render-only buttons (merge/fix/retry) do nothing", async () => {
  const s = setup(); s.sub(status()); await tick();
  for (const a of ["merge", "fix", "retry", "preview"]) click(s.host, { "data-action": a });
  assert.equal(s.events.length, 0);
});

test("AC desktop unchanged: mount is a no-op off plan/board view", () => {
  const doc = { head: el(), body: el(), createElement: el };
  assert.equal(api.mount(doc, { location: { pathname: "/project/alpha", search: "?view=run" } }), null);
  assert.match(api.CSS, /^\.mp-root\{display:none\}@media \(max-width:767px\)/);
});

test("AC after switching to 2nd project, Run dispatches with that project's repo", async () => {
  const s = setup({ withSheet: true }); s.sub(status()); await tick();
  click(s.host, { "data-slug": "beta-app" }); await tick();
  assert.equal(boards(s).at(-1), "/api/board?project=" + encodeURIComponent("o/beta-app"));
  click(s.host, { "data-action": "run", "data-label": "sprint-5" });
  assert.equal(s.events.at(-1).detail.repo, "o/beta-app");
  assert.equal(s.opened.at(-1).repo, "o/beta-app");
});
