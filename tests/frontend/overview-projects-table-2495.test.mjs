import test from "node:test";
import assert from "node:assert/strict";
import { progressSegments } from "../../apps/dashboard/static/src/overview/projects-table.js";

test("UAT counted as done by API; segments proportional", () => {
  const s = progressSegments({ done: 3, failed: 0, running: 1, total: 4 });
  assert.equal(s.done, 75); assert.equal(s.running, 25);
});
test("zero total gives empty bar, no NaN", () => {
  const s = progressSegments({ done: 0, failed: 0, running: 0, total: 0 });
  assert.deepEqual([s.total, s.done, s.failed, s.running], [0, 0, 0, 0]);
});
test("rounding to one decimal", () => {
  const s = progressSegments({ done: 1, failed: 1, running: 1, total: 3 });
  assert.equal(s.done, 33.3);
});
