import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { rowHtml as projRow } from "../../apps/dashboard/static/src/overview/projects-table.js";
import { rowHtml as envRow, driftInfo, tableHtml } from "../../apps/dashboard/static/src/overview/environments.js";

const idle = { repo: "o/r", name: "r", status: "idle", last_run: new Date(Date.now() - 3600e3).toISOString(),
  last_sprint: { status: "complete", label: "sprint-1", counts: { total: 1, done: 1 } } };
const lastRunCell = (h) => h.match(/overview\.projects-table\.last-run">([^<]*)</)[1];

test("AC1 idle row shows 'Last run · result'", () => {
  assert.match(lastRunCell(projRow(idle)), / · complete$/);
});
test("AC1 idle row without a last run does not fabricate a result", () => {
  assert.equal(lastRunCell(projRow({ ...idle, last_run: null })), "—");
});
test("AC1 non-idle row has no result suffix", () => {
  assert.doesNotMatch(lastRunCell(projRow({ ...idle, status: "running" })), /·/);
});
const card = (o) => ({ project: "p", env: "uat", commits_behind: 0, ...o });
test("AC2 drift is a chip: In sync / N behind", () => {
  assert.equal(driftInfo(0).text, "In sync");
  assert.equal(driftInfo(3).text, "3 behind");
  const h = envRow(card({ commits_behind: 3 }), null);
  assert.match(h, /<span class="ov-chip"[^>]*overview\.environments\.drift[^>]*>3 behind<\/span>/);
  assert.match(envRow(card({}), null), />In sync<\/span>/);
});
test("AC2 stale only as tooltip, never appended text", () => {
  const h = envRow(card({ commits_behind: 2, drift_stale: true, drift_age_s: 900 }), null);
  assert.match(h, /title="Drift is older than 5 minutes/);
  assert.doesNotMatch(h, /stale<|> stale/);
  assert.doesNotMatch(envRow(card({ commits_behind: 2 }), null), /title="Drift/);
});
test("AC3 Remote dispatch button removed", () => {
  const html = readFileSync("apps/dashboard/static/overview.html", "utf8");
  assert.ok(!/remote-dispatch/.test(html) && !/Remote dispatch/.test(html));
  assert.doesNotMatch(tableHtml([card({})], {}), /Remote dispatch/);
});
