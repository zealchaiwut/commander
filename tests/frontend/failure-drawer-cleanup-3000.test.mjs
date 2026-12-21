import test from "node:test";
import assert from "node:assert/strict";
import { drawerHtml } from "../../apps/dashboard/static/src/sprint-board/failure-drawer.js";

const base = { issue: 3000, sprint: "sprint-1056", title: "t", mode: "tester" };
const empty = () => drawerHtml({ ...base, steps: null, reason: "", log: "" });
const count = (s, re) => (s.match(re) || []).length;

test("AC1: no details -> exactly one empty state, none of the three lines", () => {
  const h = empty();
  assert.equal(count(h, /class="fd-empty/g), 1);
  assert.ok(!/No failure reason recorded/.test(h));
  assert.ok(!/No log excerpt available/.test(h));
  assert.ok(!/class="fd-empty fd-nosteps"/.test(h));
});

test("AC1b: with a reason, details render normally", () => {
  const h = drawerHtml({ ...base, steps: null, reason: "boom", log: "" });
  assert.match(h, /fd-agent-output/);
  assert.ok(count(h, /class="fd-empty/g) >= 1);
});

test("AC2: radio label and description are separate block elements", () => {
  const h = empty();
  const opts = h.match(/<span class="fd-opt">.*?<\/span>/g) || [];
  assert.equal(opts.length, 2);
  for (const o of opts) {
    assert.match(o, /<b class="fd-label">[^<]+<\/b><small class="fd-desc">[^<]+<\/small>/);
  }
});

test("AC3: Retry button directly follows the retry choices fieldset", () => {
  const h = empty();
  const end = h.indexOf("</fieldset>");
  assert.ok(end > 0);
  assert.match(h.slice(end + "</fieldset>".length).trimStart(), /^<button[^>]*fd-retry/);
  const actions = h.slice(h.indexOf('data-ref="history.retry-actions"'));
  assert.ok(!/fd-retry/.test(actions));
});
