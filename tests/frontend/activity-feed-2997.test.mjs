import test from "node:test";
import assert from "node:assert/strict";
import { parseFeed, hasStreamJson, feedBodyHtml, feedToggleHtml, setRaw, isRaw }
  from "../../apps/dashboard/static/src/run/activity-feed.js";
import { drawerHtml } from "../../apps/dashboard/static/src/sprint-board/failure-drawer.js";
import { logTailShellHtml, applyLogText } from "../../apps/dashboard/static/src/run/run-log-events.js";

const J = (o) => JSON.stringify(o);
const asst = (...content) => J({ type: "assistant", message: { content } });
const LOG = [
  J({ type: "system", subtype: "init" }),
  J({ type: "tool_progress", x: 1 }),
  asst({ type: "thinking", thinking: "hmm" }),
  asst({ type: "text", text: "I will fix the bug. Then test it." }),
  asst({ type: "tool_use", id: "t1", name: "Read", input: { file_path: "/a/b.py" } }),
  asst({ type: "tool_use", id: "t2", name: "Edit", input: { file_path: "/a/b.py" } }),
  asst({ type: "tool_use", id: "t3", name: "Write", input: { file_path: "/a/c.py" } }),
  asst({ type: "tool_use", id: "t4", name: "Bash", input: { command: "pytest -q" } }),
  J({ type: "user", message: { content: [{ type: "tool_result", tool_use_id: "t4", content: "== 3 failed, 41 passed in 2s ==" }] } }),
  asst({ type: "tool_use", id: "t5", name: "Bash", input: { command: "false" } }),
  J({ type: "user", message: { content: [{ type: "tool_result", tool_use_id: "t5", content: "boom", is_error: true }] } }),
  J({ type: "result", is_error: true, result: "agent crashed" }),
].join("\n");

test("AC1 parser produces feed events", () => {
  const rows = parseFeed(LOG);
  const t = rows.map((r) => r.text);
  assert.ok(t.includes("I will fix the bug."));
  assert.ok(t.includes("Read /a/b.py"));
  assert.ok(t.includes("Edited 2 files"));
  assert.ok(t.includes("Ran pytest -q → 41 passed / 3 failed"));
  assert.ok(rows.find((r) => r.text.startsWith("Ran false")).error);
  assert.ok(rows.find((r) => r.text === "agent crashed").error);
});

test("AC2 system/thinking/tool_progress hidden", () => {
  const rows = parseFeed(LOG);
  assert.equal(rows.length, 6);
  assert.deepEqual(parseFeed([J({ type: "system" }), J({ type: "tool_progress" }), "[system] hi", "[thinking] x"]), []);
});

test("AC3 raw toggle switches to original lines", () => {
  const feed = feedBodyHtml(LOG, false);
  const raw = feedBodyHtml(LOG, true);
  assert.match(feed, /af-row/);
  assert.doesNotMatch(feed, /tool_progress/);
  assert.match(raw, /tool_progress/);
  assert.match(feedToggleHtml(false), />Raw</);
  assert.match(feedToggleHtml(true), />Feed</);
});

test("AC4 Run Now panel and failure drawer share the component", () => {
  setRaw(false);
  const shell = logTailShellHtml({ issue: 1, agent: "coder", sprint: "s", project: "o/r" });
  assert.match(shell, /af-toggle/);
  const body = { scrollHeight: 0, clientHeight: 0, scrollTop: 0 };
  applyLogText(body, LOG);
  assert.match(body.innerHTML, /Read \/a\/b\.py/);
  setRaw(true);
  applyLogText(body, LOG);
  assert.match(body.textContent, /tool_progress/);
  setRaw(false);
  const d = drawerHtml({ issue: 1, log: LOG, sprint: "s", open: true });
  assert.match(d, /af-toggle/);
  assert.match(d, /Ran pytest -q → 41 passed \/ 3 failed/);
  assert.doesNotMatch(d, /tool_progress/);
});
