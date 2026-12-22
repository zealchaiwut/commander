/** Issue #3029 AC tests: autopilot night page. fetch is a spy; no live HTTP. */
import test from "node:test";
import assert from "node:assert/strict";
import * as N from "../../apps/dashboard/static/src/autopilot/night.js";

const iso = (h, m = 0) => new Date(2026, 11, 23, h, m).toISOString();
const mkRun = (over = {}) => ({
  autopilot_id: "ap1", status: "done", started_at: iso(0), finished_at: iso(5, 41), stop_at: iso(6),
  queues: [
    { project: "o/a", sprints: [
      { label: "sprint-10", state: "done", tickets: [1, 2, 3], merged: [1, 2, 3], merged_at: iso(2) },
      { label: "sprint-11", state: "parked", tickets: [4, 5], merged: [4], failed: [5], detail: "tests failed", needs_human: [] },
    ] },
    { project: "o/b", sprints: [{ label: "sprint-3", state: "done", tickets: [9], merged: [9], merged_at: iso(3) }] },
  ],
  ...over,
});
const acts = (n) => Array.from({ length: n }, (_, i) => ({
  id: "a" + i, kind: i % 2 ? "quarantine" : "retry", undoable: i % 2 === 1, project: "o/a", sprint: "sprint-10",
  created_at: iso(1), detail: { text: "x" + i }, evidence_links: ["http://e/" + i],
}));

function order(html, refs) { return refs.map((r) => html.indexOf(`data-ref="${r}"`)); }

test("order: report header, report, signoff+parked, timeline, repairs", () => {
  const html = N.pageHtml(mkRun(), acts(2));
  const idx = order(html, ["ap.report.header", "ap.report", "ap.signoff", "ap.parked", "ap.timeline", "ap.repairs"]);
  assert.ok(idx.every((i) => i >= 0), JSON.stringify(idx));
  assert.deepEqual([...idx].sort((a, b) => a - b), idx);
  assert.ok(html.includes("Copy report") && html.includes("Run overnight again"));
  assert.equal((html.match(/class="figs"/g) || []).length, 1);
});

test("header: finished shows time + stop reason; live shows Running · until", () => {
  assert.match(N.headerTitle(mkRun()), /^Finished 05:41 · /);
  assert.equal(N.headerTitle(mkRun({ status: "running", finished_at: null })), "Running · until 06:00");
});

test("signoff rows: Open UAT + Sign off; parked: Retry or Open with reason", () => {
  const html = N.pageHtml(mkRun(), []);
  assert.ok(html.includes("Open UAT") && html.includes('data-act="signoff"'));
  assert.equal(N.signoffRows(mkRun()).length, 2);
  const p = N.parkedRows(mkRun());
  assert.equal(p.length, 1);
  assert.equal(p[0].reason, "tests failed");
  assert.ok(N.parkedHtml(mkRun()).includes('data-act="retry"'));
  const human = mkRun(); human.queues[0].sprints[1].needs_human = [5];
  const h = N.parkedHtml(human);
  assert.ok(!h.includes('data-act="retry"') && h.includes("Open"));
});

test("timeline: lane per project, blocks with x/y, repair dots", () => {
  const html = N.timelineHtml({ ...mkRun(), actions: acts(2) });
  assert.equal((html.match(/data-ref="ap.timeline.block"/g) || []).length, 3);
  assert.ok(html.includes("10 · 3/3"));
  assert.ok(html.includes('data-ref="ap.timeline.dot"') && html.includes('title="x0"'));
});

test("repairs: first 7 + show all; Undo only on undoable rows", () => {
  const a = acts(10);
  const html = N.repairsHtml(a);
  assert.equal((html.match(/<tr data-id/g) || []).length, 7);
  assert.ok(html.includes("show all"));
  assert.equal((html.match(/data-act="undo"/g) || []).length, a.slice(0, 7).filter((x) => x.undoable).length);
  assert.equal((N.repairsHtml(a, true).match(/<tr data-id/g) || []).length, 10);
  assert.ok(html.includes("Quarantine"));
});

test("empty state: one line + Run overnight button", () => {
  const html = N.pageHtml(null, []);
  assert.ok(html.includes("No autopilot run yet.") && html.includes("Run overnight"));
  assert.ok(!html.includes("ap.signoff"));
});

function fakeRoot() {
  const l = {};
  return { innerHTML: "", addEventListener: (t, fn) => { l[t] = fn; }, click: (t) => l.click({ target: t, preventDefault() {} }) };
}
const el = (attrs, row) => ({ getAttribute: (k) => attrs[k], closest: (s) => (s === "[data-act]" ? el(attrs, row) : row), textContent: "" });
const resp = (j) => ({ ok: true, status: 200, json: async () => j });

test("mount: loads latest (or by id) and renders; polls while live", async () => {
  const urls = [];
  const f = async (u) => { urls.push(u); return u.includes("/actions") ? resp({ actions: [] }) : resp(mkRun({ status: "running", finished_at: null })); };
  const root = fakeRoot();
  const m = N.mountNight(root, { fetch: f, pathname: "/autopilot", pollMs: 5 });
  await new Promise((r) => setTimeout(r, 40));
  m.stop();
  assert.equal(urls[0], "/api/autopilot/latest");
  assert.ok(urls.filter((u) => u === "/api/autopilot/latest").length >= 2, "re-polled in place");
  assert.ok(root.innerHTML.includes("Running · until"));
  const urls2 = [];
  const m2 = N.mountNight(fakeRoot(), { fetch: async (u) => { urls2.push(u); return u.includes("/actions") ? resp({ actions: [] }) : resp(mkRun()); }, pathname: "/autopilot/ap9" });
  await new Promise((r) => setTimeout(r, 10)); m2.stop();
  assert.equal(urls2[0], "/api/autopilot/ap9");
});

test("sign off: confirm gate, then POSTs uat-signoff; declined = no call", async () => {
  const calls = [];
  const f = async (u, o) => { calls.push([u, o && o.method]); return u.includes("/actions") ? resp({ actions: [] }) : resp(mkRun()); };
  for (const [ok, expected] of [[false, 0], [true, 1]]) {
    calls.length = 0;
    const root = fakeRoot();
    const m = N.mountNight(root, { fetch: f, pathname: "/autopilot", confirm: () => ok });
    await new Promise((r) => setTimeout(r, 10));
    const row = { getAttribute: (k) => ({ "data-sprint": "sprint-10", "data-project": "o/a" }[k]) };
    await root.click(el({ "data-act": "signoff" }, row));
    assert.equal(calls.filter(([u, mth]) => mth === "POST" && u === "/api/sprints/sprint-10/uat-signoff").length, expected);
    m.stop();
  }
});

test("undo posts /api/repairs/{id}/undo", async () => {
  const calls = [];
  const f = async (u, o) => { calls.push([u, o && o.method]); return u.includes("/actions") ? resp({ actions: acts(2) }) : resp(mkRun()); };
  const root = fakeRoot();
  const m = N.mountNight(root, { fetch: f, pathname: "/autopilot" });
  await new Promise((r) => setTimeout(r, 10));
  await root.click(el({ "data-act": "undo", "data-action-id": "a1" }, null));
  assert.ok(calls.some(([u, mth]) => u === "/api/repairs/a1/undo" && mth === "POST"));
  m.stop();
});

test("retry posts retry-child with ticket", async () => {
  const calls = [];
  const f = async (u, o) => { calls.push([u, o && o.method, o && o.body]); return u.includes("/actions") ? resp({ actions: [] }) : resp(mkRun()); };
  const root = fakeRoot();
  const m = N.mountNight(root, { fetch: f, pathname: "/autopilot" });
  await new Promise((r) => setTimeout(r, 10));
  const row = { getAttribute: (k) => ({ "data-sprint": "sprint-11", "data-project": "o/a", "data-ticket": "5" }[k]) };
  await root.click(el({ "data-act": "retry" }, row));
  const c = calls.find(([u]) => u === "/api/sprints/sprint-11/retry-child");
  assert.ok(c && JSON.parse(c[2]).tickets[0] === 5);
  m.stop();
});
