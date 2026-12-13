import test from "node:test";
import assert from "node:assert/strict";
import { listHtml, lastRunLine } from "../../apps/dashboard/static/src/overview/needs-attention.js";
import { startedByLabel } from "../../apps/dashboard/static/src/run/run-header.js";

test("AC2: Overview line shows last-run counts, never 'All clear'", () => {
  const html = listHtml([], [{ project: "commander", sprint: 7, status: "finished", run_status: "completed",
    finished_at: "2026-12-12T10:30:00Z", passed: 5, failed: 2 }], Date.now());
  assert.match(html, /5 passed, 2 failed/);
  assert.match(html, /completed/);
  assert.match(html, /2026-12-12 10:30/);
  assert.doesNotMatch(html, /All clear/i);
});

test("AC2: no data still never says All clear", () => {
  assert.doesNotMatch(listHtml([], [], Date.now()), /All clear/i);
  assert.doesNotMatch(lastRunLine({ project: "p" }), /All clear/i);
});

test("AC3: Started by renders Claude Code", () => {
  assert.equal(startedByLabel({ started_by: "Claude Code" }), "Started by Claude Code");
  assert.equal(startedByLabel({ started_by: "claude-code" }), "Started by Claude Code");
  assert.equal(startedByLabel({ started_by: "api" }), "Started by api");
  assert.equal(startedByLabel({}), "Started by unknown");
});
