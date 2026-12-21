import test from "node:test";
import assert from "node:assert/strict";
import { renderAttention, snapshotRows } from "../../apps/dashboard/static/src/overview/needs-attention.js";

const row = (kind, sprint, extra = {}) => ({ kind, repo: "o/r", sprint, title: "t" + sprint, ...extra });
const fixtures = [
  { rows: [] },
  { rows: [row("failed", "s1")] },
  { rows: [row("failed", "s1"), row("uat_waiting", "s2"), row("not_ready", "s3")] },
  { rows: [row("not_ready", "s4"), row("ready_to_merge", "s5")], summary: { projects: 1 } },
];

test("badge count equals rendered rows, one snapshot, several fixtures", () => {
  for (const snap of fixtures) {
    let listRows, badge;
    renderAttention(snap, { list: (_h, r) => { listRows = r; }, badge: (t) => { badge = t; } });
    assert.equal(badge, String(listRows.length));
    assert.equal(badge, String(snap.rows.length));
  }
});

test("badge is not rendered before the list", () => {
  const order = [];
  renderAttention(fixtures[2], {
    list: () => order.push("list"), summary: () => order.push("summary"), badge: () => order.push("badge"),
  });
  assert.ok(order.indexOf("list") < order.indexOf("badge"));
  assert.equal(order.filter((x) => x === "badge").length, 1);
});

test("running sprint never appears in not-ready group", () => {
  const snap = { rows: [row("not_ready", "s1"), row("not_ready", "s2", { view_status: "running" }), row("failed", "s3")],
    running_sprints: [{ repo: "o/r", sprint: "s1" }] };
  const rows = snapshotRows(snap);
  assert.deepEqual(rows.map((r) => r.sprint), ["s3"]);
  let badge, html;
  renderAttention(snap, { list: (h) => { html = h; }, badge: (t) => { badge = t; } });
  assert.equal(badge, "1");
  assert.ok(!html.includes("ts1") && !html.includes("ts2"));
});
