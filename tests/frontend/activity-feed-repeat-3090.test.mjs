import test from "node:test";
import assert from "node:assert/strict";
import { parseFeed, fmtTime } from "../../apps/dashboard/static/src/run/activity-feed.js";
import { fmtClock } from "../../apps/dashboard/static/src/run/run-dates.js";

const J = (o) => JSON.stringify(o);
const use = (id, cmd) => J({ type: "assistant", message: { content: [{ type: "tool_use", id, name: "Bash", input: { command: cmd } }] } });
const res = (id, content) => J({ type: "user", message: { content: [{ type: "tool_result", tool_use_id: id, content }] } });

test("two identical calls keep both results", () => {
  const rows = parseFeed([use("a", "pytest -q"), res("a", "3 passed"), use("b", "pytest -q"), res("b", "2 failed, 1 passed")]);
  assert.equal(rows.length, 2);
  assert.match(rows[0].text, /3 passed/);
  assert.match(rows[1].text, /2 failed/);
});

test("results arriving out of order map to the right call", () => {
  const rows = parseFeed([use("a", "pytest -q"), use("b", "pytest -q"), res("b", "2 failed"), res("a", "9 passed")]);
  assert.equal(rows.length, 2);
  assert.match(rows[0].text, /9 passed/);
  assert.match(rows[1].text, /2 failed/);
});

test("time uses Asia/Bangkok", () => {
  const ts = "2026-01-01T00:30:00Z";
  assert.equal(fmtTime(ts), "07:30");
  assert.equal(fmtTime(ts), fmtClock(ts));
  const rows = parseFeed([J({ type: "assistant", timestamp: ts, message: { content: [{ type: "text", text: "Hi." }] } })]);
  assert.equal(rows[0].time, "07:30");
});
