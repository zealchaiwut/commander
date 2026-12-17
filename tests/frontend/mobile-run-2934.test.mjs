// Behavioural tests for issue #2934 (mobile Run screen).
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const path = new URL("../../apps/dashboard/static/mobile-run.js", import.meta.url).pathname;
const api = require(path);

const run = (over = {}) => ({ run_id: "r1", sprint_label: "sprint-9", status: "running", current_issue: 12, current_step: "coder",
  ticket_titles: { 11: "First", 12: "Second", 13: "Third", 14: "Fourth" },
  ticket_statuses: [{ issue: 13, status: "done" }, { issue: 11, status: "failed" }, { issue: 12, status: "running" }, { issue: 14, status: "queued" }],
  outcomes: [{ issue: 11, ok: false, step: "tester", detail: "boom\nmore" }], ...over });

test("AC log tail: last 4 non-empty lines", () => {
  assert.deepEqual(api.lastLines("a\nb\n\nc\nd\ne\nf\n", 4), ["c", "d", "e", "f"]);
  assert.deepEqual(api.lastLines("", 4), []);
  assert.equal(api.TAIL_LINES, 4); assert.equal(api.TAIL_MS, 3000);
});

test("AC empty state for log", () => {
  assert.match(api.nowHtml(run(), []), /No log output yet/);
  assert.match(api.nowHtml(run({ status: "done" }), null), /No active step/);
  assert.match(api.nowHtml(run(), ["l1", "l2"]), /l1\nl2/);
});

test("AC ticket ordering preserved and failed row only for failed", () => {
  const rows = api.deriveRows(run());
  assert.deepEqual(rows.map(r => r.issue), [13, 11, 12, 14]);
  assert.deepEqual(rows.map(r => r.failed), [false, true, false, false]);
  assert.match(rows[1].reason, /tester · boom/);
  const h = api.ticketsHtml(run());
  assert.equal((h.match(/data-ref="m.run-failed-row"/g) || []).length, 1);
  assert.ok(h.indexOf("#13") < h.indexOf("#11") && h.indexOf("#11") < h.indexOf("#12") && h.indexOf("#12") < h.indexOf("#14"));
});

test("AC header and controls render", () => {
  const h = api.headerHtml(run(), "alpha", false);
  for (const r of ["m.run-header", "m.run-controls"]) assert.ok(h.includes(`data-ref="${r}"`));
  assert.match(h, /Sprint 9/); assert.match(h, /Running/);
  assert.match(api.headerHtml(run(), "alpha", true), /Stopping/);
});

function el() {
  const e = { _html: "", hidden: false, textContent: "", children: [], q: {}, listeners: {}, classList: { add() {} },
    set innerHTML(v) { this._html = v; }, get innerHTML() { return this._html; },
    setAttribute() {}, appendChild(c) { this.children.push(c); }, addEventListener(t, f) { this.listeners[t] = f; },
    querySelector(s) { return this.q[s] ||= el(); } };
  return e;
}
function mount(runObj, { ok = true } = {}) {
  const doc = { head: el(), body: el(), hidden: false, createElement: el, addEventListener() {} };
  const fetches = [];
  let sub;
  const win = { location: { pathname: "/project/alpha", search: "?view=run" }, CustomEvent: class { constructor(t, o) { this.type = t; this.detail = o.detail; } },
    setInterval: () => 1, clearInterval() {},
    fetch: (u, o) => { fetches.push([u, o && o.method]); return Promise.resolve({ ok, status: ok ? 200 : 500, text: () => Promise.resolve("") }); },
    commanderStatus: { subscribe: f => { sub = f; }, start() {}, limitedFetch: (u) => { fetches.push([u, "LIM"]); return Promise.resolve({ ok: true, text: () => Promise.resolve("1\n2\n3\n4\n5\n6") }); },
      dispatchRunCached: () => Promise.resolve(runObj) } };
  const events = [];
  doc.dispatchEvent = e => events.push(e);
  const host = api.mount(doc, win);
  return { host, doc, win, fetches, events, sub, h: host.querySelector(".mr-h"), n: host.querySelector(".mr-n") };
}
const target = (attrs) => ({ closest: () => ({ getAttribute: k => attrs[k], disabled: false }), });
const flush = () => new Promise(r => setTimeout(r, 5));

test("AC stop confirm / cancel paths", async () => {
  const m = mount(run());
  await m.sub({ projects: [{ project: "o/alpha", running: { run_id: "r1" } }] });
  await flush();
  const click = m.host.listeners.click;
  const conf = m.h.querySelector(".mr-confirm");
  assert.equal(conf.hidden, true);
  click({ target: target({ "data-action": "stop" }), preventDefault() {} });
  assert.equal(conf.hidden, false);
  assert.equal(m.fetches.filter(f => f[1] === "POST").length, 0);
  click({ target: target({ "data-action": "stop-cancel" }), preventDefault() {} });
  assert.equal(conf.hidden, true);
  assert.equal(m.fetches.filter(f => f[1] === "POST").length, 0);
  click({ target: target({ "data-action": "stop" }), preventDefault() {} });
  click({ target: target({ "data-action": "stop-confirm" }), preventDefault() {} });
  await flush();
  const posts = m.fetches.filter(f => f[1] === "POST");
  assert.deepEqual(posts, [["/api/sprints/dispatch/r1/stop", "POST"]]);
});

test("AC log tail polled via shared limitedFetch with tail=4", async () => {
  const m = mount(run());
  await m.sub({ projects: [{ project: "o/alpha", running: { run_id: "r1" } }] });
  await flush();
  const lim = m.fetches.filter(f => f[1] === "LIM");
  assert.ok(lim.length >= 1);
  assert.match(lim[0][0], /\/api\/sprints\/dispatch\/r1\/log\?.*tail=4/);
  assert.match(m.n.innerHTML, /3\n4\n5\n6/); assert.doesNotMatch(m.n.innerHTML, /\n2\n/);
});

test("AC failed row opens Retry sheet; non-failed does not", async () => {
  const m = mount(run());
  await m.sub({ projects: [{ project: "o/alpha", running: { run_id: "r1" } }] });
  await flush();
  const opened = [];
  m.win.commanderRetrySheet = { open: c => opened.push(c) };
  const click = m.host.listeners.click;
  let prevented = false;
  click({ target: target({ "data-ref": "m.run-failed-row", "data-issue": "11" }), preventDefault() { prevented = true; } });
  assert.equal(opened.length, 1); assert.equal(opened[0].issue, 11); assert.ok(prevented);
  assert.equal(m.events[0].type, "commander:retry-sheet");
  // non-failed row: no data-action nor failed-row ref -> closest returns null in real DOM
  click({ target: { closest: () => null } });
  assert.equal(opened.length, 1);
  const h = api.ticketsHtml(run());
  assert.doesNotMatch(h.split('data-issue="12"')[0].split("<div class=\"mr-trow").pop() || "", /failed-row/);
});

test("not mounted off run view", () => {
  const doc = { head: el(), body: el(), createElement: el };
  assert.equal(api.mount(doc, { location: { pathname: "/project/a", search: "" } }), null);
  assert.equal(api.mount(doc, { location: { pathname: "/", search: "?view=run" } }), null);
});

test("desktop: CSS hides root outside mobile media query", () => {
  assert.ok(api.CSS.startsWith(".mr-root{display:none}@media (max-width:767px){"));
});
