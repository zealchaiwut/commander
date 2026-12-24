import { test } from "node:test";
import assert from "node:assert/strict";
import {
  planBacklogPanelHtml, planBacklogCounts, planFilterTickets, planBacklogListHtml,
  planBacklogFootHtml, planBacklogFiltersHtml, planBacklogRowHtml,
} from "../../apps/dashboard/static/src/sprint-board/plan-backlog.js";

const AC = "## Acceptance Criteria\n- x";
const T = [
  { number: 1, title: "Alpha feature", body: AC, labels: ["size-S"] },
  { number: 2, title: "Beta thing", body: "none", labels: [] },
  { number: 3, title: "Gamma alpha", body: AC, labels: [{ name: "size-M" }] },
  { number: 40, title: "Delta", body: "", labels: ["size-XL"] },
];
const st = (o = {}) => ({ tickets: T, search: "", filter: "all", size: "", repo: "o/r", ...o });

test("AC1 header: Backlog, count, tickets not in a sprint", () => {
  const h = planBacklogPanelHtml(st());
  assert.match(h, /<b>Backlog<\/b>/);
  assert.match(h, /data-role="count">4</);
  assert.match(h, /tickets not in a sprint/);
});

test("AC2 search by number or title", () => {
  assert.deepEqual(planFilterTickets(T, "alpha", "all").map((t) => t.number), [1, 3]);
  assert.deepEqual(planFilterTickets(T, "#40", "all").map((t) => t.number), [40]);
  assert.deepEqual(planFilterTickets(T, "2", "all").map((t) => t.number), [2]);
});

test("AC3 one filter row: All/Ready/No AC/No estimate + Size select; counts follow search", () => {
  const f = planBacklogFiltersHtml(st());
  assert.match(f, /All 4/); assert.match(f, /Ready 2/); assert.match(f, /No AC 2/); assert.match(f, /Not estimated 1/);
  for (const z of ["S", "M", "L", "XL"]) assert.match(f, new RegExp(`value="${z}"`));
  assert.match(f, />Size</);
  const panel = planBacklogPanelHtml(st());
  assert.equal((panel.match(/data-role="filters"/g) || []).length, 1);
  const c = planBacklogCounts(T, "alpha");
  assert.deepEqual(c, { all: 2, ready: 2, "needs-ac": 0, unestimated: 0 });
  assert.deepEqual(planFilterTickets(T, "", "needs-ac").map((t) => t.number), [2, 40]);
  assert.deepEqual(planFilterTickets(T, "", "all", "M").map((t) => t.number), [3]);
});

test("AC4 rows: number+title link to GitHub, AC and size chips", () => {
  const r = planBacklogRowHtml(T[0], "o/r");
  assert.match(r, /href="https:\/\/github.com\/o\/r\/issues\/1"/);
  assert.match(r, /#1/); assert.match(r, /Alpha feature/);
  assert.match(r, /data-ac="present"/); assert.match(r, /data-size="S"/);
  const r2 = planBacklogRowHtml(T[1], "o/r");
  assert.match(r2, /data-ac="missing"/); assert.match(r2, /data-size=""/);
});

test("AC5 removed: no drag handles, draggable, menu, Suggest fill", () => {
  const h = planBacklogPanelHtml(st());
  assert.doesNotMatch(h, /draggable|plan-bl-handle|plan-bl-menu|Suggest fill|···|data-drag/i);
  assert.doesNotMatch(planBacklogListHtml(T, "", "all", "", "o/r"), /draggable|handle|···/);
});

test("AC6 footer: Showing x of N + Bulk create hint", () => {
  const f = planBacklogFootHtml(st({ filter: "needs-ac" }));
  assert.match(f, /Showing 2 of 4/);
  assert.match(f, /To put tickets in a sprint, use Bulk create\./);
});
