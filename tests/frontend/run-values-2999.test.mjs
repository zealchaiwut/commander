import test from "node:test";
import assert from "node:assert/strict";
import { fmtDate, fmtClock, parseTs } from "../../apps/dashboard/static/src/run/run-dates.js";
import { eventRowHtml, fmtLastRun, idleHtml } from "../../apps/dashboard/static/src/run/run-log-events.js";
import { clockTime, deriveSegments, runHeaderHtml } from "../../apps/dashboard/static/src/run/run-header.js";
import { deriveRows } from "../../apps/dashboard/static/src/run/run-tickets.js";

const NOW = Date.parse("2026-12-21T10:00:00Z");
const BAD = [null, undefined, "", "garbage", "0000-99-99", NaN, {}];

test("AC1 no Invalid Date / NaN for bad inputs", () => {
  for (const b of BAD) {
    for (const out of [fmtDate(b, NOW), fmtClock(b), clockTime(b), fmtLastRun(b, NOW)]) {
      assert.equal(out, "");
    }
  }
  const html = runHeaderHtml({ sprint_label: "sprint-1", status: "running", started_at: "garbage", ticket_statuses: [{ issue: 1, status: "running" }] });
  assert.ok(!/Invalid Date|NaN/.test(html));
  const ev = eventRowHtml({ type: "dispatched", at: "bad", dispatcher: "Claude Code" });
  assert.ok(!/Invalid Date|NaN/.test(ev));
});

test("AC2 relative under 24h, else Bangkok date", () => {
  assert.equal(fmtDate(NOW - 5 * 60000, NOW), "5 min ago");
  assert.equal(fmtDate(NOW - 3 * 3600000, NOW), "3 h ago");
  // 2026-12-20T22:49Z = 21 Dec 05:49 Bangkok (UTC+7); >24h before NOW
  assert.equal(fmtDate("2026-12-20T22:49:00Z", Date.parse("2026-12-22T10:00:00Z")), "21 Dec 05:49");
  assert.equal(fmtDate("2026-12-20T22:49:00", Date.parse("2026-12-22T10:00:00Z")), "21 Dec 05:49");
  assert.equal(fmtClock("2026-12-21T05:52:00Z"), "12:52");
});

test("AC3 events line plain text", () => {
  const h = eventRowHtml({ type: "dispatched", at: "2026-12-21T05:52:00Z", dispatcher: "Claude Code" });
  const text = h.replace(/<[^>]+>/g, "");
  assert.match(text, /12:52\s*·\s*Dispatched by Claude Code/);
  assert.ok(!h.includes("—") && !h.includes("·—·"));
  assert.ok(!/<a[\s>]|class="st /.test(h));
  assert.ok(!/run-ev-ticket/.test(h));
});

test("AC4 header and ticket list share run order", () => {
  const run = { ticket_statuses: [{ issue: 30, status: "done" }, { issue: 5, status: "running" }, { issue: 17, status: "queued" }] };
  const a = deriveSegments(run).map((s) => s.issue);
  const b = deriveRows(run).map((r) => r.issue);
  assert.deepEqual(a, [30, 5, 17]);
  assert.deepEqual(b, a);
});
