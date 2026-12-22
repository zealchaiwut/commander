/** Issue #3027 AC tests: Run overnight sheet + desktop dispatch autopilot checkbox. No live HTTP. */
import test from "node:test";
import assert from "node:assert/strict";
import * as M from "../../apps/dashboard/static/src/sprint-board/autopilot-sheet.js";

const PREVIEW = { queues: [
  { project: "o/a", sprints: [{ label: "sprint-10", readiness: "ready" }, { label: "sprint-11", readiness: "fix_first", reason: "missing acceptance criteria" }, { label: "sprint-12", readiness: "ready" }] },
  { project: "o/b", sprints: [{ label: "sprint-3", readiness: "running_joins_first" }, { label: "sprint-4", readiness: "ready" }] },
  { project: "o/c", sprints: [{ label: "sprint-1", readiness: "excluded", reason: "no ready sprints" }] },
], est_lanes: { "o/a": [{ sprint: "sprint-10", start: new Date(Date.now() + 1e6).toISOString(), end: new Date(Date.now() + 2e6).toISOString() }] } };

function makeEnv(calls) {
  const listeners = {};
  const mk = () => ({ innerHTML: "", className: "", listeners: {}, addEventListener(t, f) { this.listeners[t] = f; }, removeEventListener() {}, remove() { this.removed = true; }, querySelector: () => null, appendChild() {} });
  const doc = { head: mk(), body: mk(), getElementById: () => null, createElement: mk,
    addEventListener(t, f) { listeners[t] = f; }, removeEventListener() {}, dispatchEvent() {} };
  const fetch = async (url, opts = {}) => {
    calls.push({ url, body: opts.body ? JSON.parse(opts.body) : null, headers: opts.headers });
    let j = {};
    if (url === "/api/projects") j = { projects: [{ repo: "o/a", name: "A" }, { repo: "o/b", name: "B" }, { repo: "o/c", name: "C" }] };
    else if (url === "/api/autopilot/preview") j = PREVIEW;
    else if (url === "/api/autopilot") j = { id: "r1" };
    return { ok: true, status: 200, json: async () => j };
  };
  return { doc, fetch };
}
const ev = (attrs, extra = {}) => ({ target: { getAttribute: (k) => attrs[k] ?? null, closest: () => null, ...extra } });

test("queues grouped per project; chips; not-ready excluded with reason", async () => {
  const calls = [], { doc, fetch } = makeEnv(calls);
  globalThis.localStorage = { getItem: () => "tok" };
  const s = M.createAutopilotSheet({ doc, fetch, toast() {}, debounceMs: 0 });
  await s.open();
  const st = s.state();
  assert.equal(st.groups.length, 3);
  assert.equal(M.chipFor(st.groups[0].rows[1]).text, "Missing AC · fix first");
  assert.equal(M.chipFor(st.groups[1].rows[0]).text, "Running · joins as first");
  assert.equal(st.groups[2].included, false);
  const html = M.queuesHtml(st);
  assert.match(html, /Not ready: no ready sprints/);
  assert.match(html, /already running/);
  assert.match(html.split("already running")[0].split("<input").pop(), /disabled/);
  assert.equal(calls.find((c) => c.url === "/api/autopilot/preview").body.projects[0].sprints, "all_ready");
});

test("estimate lanes + start label updates with N", async () => {
  const calls = [], { doc, fetch } = makeEnv(calls);
  const s = M.createAutopilotSheet({ doc, fetch, toast() {}, debounceMs: 0 });
  await s.open();
  const st = s.state();
  assert.match(M.estimateHtml(st), /aps-lane/);
  assert.match(M.estimateHtml(st), /ICA slots/);
  assert.equal(M.startLabel(st), "Start autopilot · 5 sprints");
  st.groups[0].rows[0].checked = false;
  assert.equal(M.startLabel(st), "Start autopilot · 4 sprints");
  assert.match(M.sheetHtml(st), /Cancel/);
  assert.match(M.sheetHtml(st), /data-ref="ap\.limits"/);
  assert.equal((M.sheetHtml(st).match(/data-switch=/g) || []).length, 4);
});

test("order/checkbox/stop changes re-run preview with new body", async () => {
  const calls = [], { doc, fetch } = makeEnv(calls);
  const s = M.createAutopilotSheet({ doc, fetch, toast() {}, debounceMs: 0 });
  const root = await s.open();
  const before = calls.filter((c) => c.url === "/api/autopilot/preview").length;
  const wait = () => new Promise((r) => setTimeout(r, 20));
  const g = () => s.state().groups[0];
  // checkbox
  root.listeners.change(ev({ "data-act": "row" }, { checked: false, closest: (sel) => sel === "[data-label]" ? { getAttribute: () => "sprint-10" } : { getAttribute: () => "o/a" } }));
  await wait();
  let last = calls.filter((c) => c.url === "/api/autopilot/preview").at(-1);
  assert.ok(calls.filter((c) => c.url === "/api/autopilot/preview").length > before);
  assert.deepEqual(last.body.projects.find((p) => p.project === "o/a").sprints, ["sprint-11", "sprint-12"]);
  // stop time
  root.listeners.change(ev({ "data-act": "stop" }, { value: "05:00" }));
  await wait();
  last = calls.filter((c) => c.url === "/api/autopilot/preview").at(-1);
  assert.equal(last.body.policy.stop_at, "05:00");
  // reorder
  M.moveRow(g(), "sprint-12", "sprint-10");
  assert.equal(g().rows[0].label, "sprint-12");
});

test("running row cannot be moved", () => {
  const g = { rows: [{ label: "r", readiness: "running_joins_first" }, { label: "a", readiness: "ready" }, { label: "b", readiness: "ready" }] };
  M.moveRow(g, "r", "b"); assert.equal(g.rows[0].label, "r");
  M.moveRow(g, "b", "r"); assert.equal(g.rows[0].label, "r");
});

test("start posts remaining sprints in shown order with bearer token and closes", async () => {
  const calls = [], { doc, fetch } = makeEnv(calls);
  globalThis.localStorage = { getItem: () => "tok" };
  let started = null;
  const s = M.createAutopilotSheet({ doc, fetch, toast() {}, debounceMs: 0, onStarted: (r) => { started = r; } });
  await s.open();
  const st = s.state();
  st.groups[0].rows[0].checked = false;
  M.moveRow(st.groups[0], "sprint-12", "sprint-10");
  const res = await s.start();
  const c = calls.find((x) => x.url === "/api/autopilot");
  assert.equal(c.headers.Authorization, "Bearer tok");
  const a = c.body.projects.find((p) => p.project === "o/a");
  assert.deepEqual(a.sprints, ["sprint-12", "sprint-11"]);
  assert.equal(started.id, "r1"); assert.ok(res);
  assert.equal(s.root(), null);
});

test("desktop dispatch sheet: checkbox unchecked by default, queue shown when checked, confirm label", async () => {
  const calls = [], { doc, fetch } = makeEnv(calls);
  globalThis.localStorage = { getItem: () => "tok" };
  const s = M.createAutopilotSheet({ doc, fetch, toast() {}, debounceMs: 0 });
  const root = await s.openDispatch("sprint-10", "o/a");
  let st = s.state();
  assert.equal(st.autopilot, false);
  let html = M.dispatchSheetHtml(st, { label: "sprint-10" });
  assert.doesNotMatch(html, /type="checkbox" data-act="autopilot" checked/);
  assert.doesNotMatch(html, /ap\.m-queue/);
  assert.match(html, /Run Sprint 10/);
  assert.equal(calls.filter((c) => c.url === "/api/autopilot/preview").length, 0);
  root.listeners.change(ev({ "data-act": "autopilot" }, { checked: true }));
  await new Promise((r) => setTimeout(r, 30));
  st = s.state();
  assert.equal(st.autopilot, true);
  assert.equal(calls.find((c) => c.url === "/api/autopilot/preview").body.projects[0].project, "o/a");
  html = M.dispatchSheetHtml(st, { label: "sprint-10" });
  assert.match(html, /ap\.m-queue/);
  assert.match(html, /Start autopilot · \d+ sprints?/);
});

test("never remembered: reopening resets state to defaults", async () => {
  const calls = [], { doc, fetch } = makeEnv(calls);
  const s = M.createAutopilotSheet({ doc, fetch, toast() {}, debounceMs: 0 });
  await s.openDispatch("sprint-10", "o/a");
  s.state().autopilot = true; s.state().stopAt = "03:00";
  s.close();
  await s.openDispatch("sprint-10", "o/a");
  assert.equal(s.state().autopilot, false);
  assert.equal(s.state().stopAt, "07:00");
  s.close();
  await s.open();
  assert.equal(s.state().stopAt, "07:00");
  assert.ok(!("autopilot" in s.state()) || !s.state().autopilot);
});
