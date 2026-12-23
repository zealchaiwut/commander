// Issue #3030 AC tests: mobile Now card, mobile dispatch checkbox, Overview chip. No live HTTP.
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { autopilotChipText } from "../../apps/dashboard/static/src/overview/needs-attention.js";
const require = createRequire(import.meta.url);
const now = require(new URL("../../apps/dashboard/static/mobile-now.js", import.meta.url).pathname);
const dsp = require(new URL("../../apps/dashboard/static/mobile-dispatch.js", import.meta.url).pathname);

const ap = { active: true, autopilot_id: "ap1", status: "running", stop_at: "2026-12-23T06:00:00", est_end: "2026-12-23T05:30:00",
  project_count: 2, projects: [{ project: "o/alpha", done: 1, total: 3 }, { project: "o/beta", done: 2, total: 2 }],
  current: { project: "o/alpha", sprint: "sprint-4", step: "coder" }, repairs: 1, parked: 2 };

test("card: absent without active autopilot", () => {
  assert.equal(now.autopilotHtml(null), "");
  assert.equal(now.autopilotHtml({ active: false }), "");
});
test("card: until/ends, bars x/y, step, counts, actions, confirm sheet", () => {
  const h = now.autopilotHtml(ap);
  for (const s of ['data-ref="ap.m-card"', "until 06:00", "ends ~05:30", "1/3", "2/2", "Now: ", "sprint-4", "coder",
    "1 repair ·", "2 tickets parked", "Open night", "Pause", "Stop", 'data-ref="ap.m-stop-confirm"']) assert.ok(h.includes(s), s);
  assert.ok(h.includes('href="/autopilot/ap1"'));
});
test("card: paused shows Resume", () => {
  assert.ok(now.autopilotHtml({ ...ap, status: "paused" }).includes("Resume"));
});
test("card renders above Needs you", () => {
  const secs = {};
  const host = { querySelector(sel) { return secs[/"([^"]+)"/.exec(sel)[1]] ||= { innerHTML: "" }; } };
  now.render(host, { projects: [], autopilot: ap }, { rows: [] });
  assert.ok(secs["m.autopilot"].innerHTML.includes("ap.m-card"));
});
test("parked tickets appear in Needs you", () => {
  const rows = [{ id: "9", type: "parked", ticket: 7, title: "T", project: "a", actions: [{ type: "open_night", href: "/autopilot/ap1" }] }];
  const n = now.needsYou(rows);
  assert.equal(n.length, 1);
  assert.equal(n[0].label, "Open");
  assert.equal(n[0].action.type, "open_night");
});

const ctx = { sprint: "sprint-9", repo: "o/a" };
const preview = { queues: [{ project: "o/a", sprints: [{ label: "sprint-9", readiness: "ready" }, { label: "sprint-10", readiness: "ready" }, { label: "sprint-11", readiness: "blocked" }] }] };
const st = (o) => ({ mode: "overnight", signoff: true, pf: null, status: {}, running: null, ctx, autopilot: false, ap: null, ...o });

test("dispatch: checkbox unchecked by default, no queue", () => {
  const h = dsp.sheetHtml(ctx, st());
  assert.ok(h.includes('data-ref="ap.m-checkbox"') && h.includes("Autopilot (overnight)"));
  assert.doesNotMatch(h, /name="mds-autopilot" checked/);
  assert.ok(!h.includes("ap.m-queue"));
  assert.ok(h.includes("Run Sprint 9"));
});
test("dispatch: checked shows queue, stop time, fixer, note and Start label", () => {
  const h = dsp.sheetHtml(ctx, st({ autopilot: true, ap: { defaults: { stop_at: "06:30", repairs: { L3_fixer: false } }, preview } }));
  assert.ok(h.includes('data-ref="ap.m-queue"'));
  assert.ok(h.includes("06:30") && h.includes("Fixer") && h.includes("<b>off</b>"));
  assert.ok(h.includes("Start autopilot · 2 sprints"));
  assert.ok(h.includes('Other projects: add them from desktop "Run overnight"'));
});
test("dispatch: queue is this sprint then following ready sprints, this project only", () => {
  assert.deepEqual(dsp.apSprints(ctx, preview), ["sprint-9", "sprint-10"]);
  const b = dsp.apBody(ctx, preview, { ap: { defaults: { stop_at: "06:30" } } });
  assert.deepEqual(b.projects, [{ project: "o/a", sprints: ["sprint-9", "sprint-10"] }]);
  assert.equal(dsp.apStartLabel(1), "Start autopilot · 1 sprint");
});

test("chip: text with project count and end time", () => {
  assert.equal(autopilotChipText({ active: true, project_count: 2, est_end: new Date(2026, 11, 23, 2, 30).toISOString() }),
    "Autopilot running · 2 projects · ends ~02:30");
  assert.equal(autopilotChipText({ active: true, project_count: 1, stop_at: new Date(2026, 11, 23, 7, 5).toISOString() }),
    "Autopilot running · 1 project · ends ~07:05");
  assert.equal(autopilotChipText({ active: false }), "");
  assert.equal(autopilotChipText(null), "");
});
