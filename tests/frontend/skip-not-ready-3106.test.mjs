import test from "node:test";
import assert from "node:assert/strict";
import { skippedHtml, rowHtml, renderAttention } from "../../apps/dashboard/static/src/overview/needs-attention.js";

const row = { id: "r1", kind: "not_ready", repo: "o/a", project: "Perf Coach", sprint: "sprint-197", reason: "Not ready: no AC",
  actions: [{ type: "skip", label: "Skip" }, { type: "fix_readiness", label: "Fix readiness", href: "/x" }] };

test("Skip button renders beside Fix readiness", () => {
  const h = rowHtml(row, Date.now());
  assert.match(h, /data-action="skip"[^>]*>Skip</);
  assert.ok(h.indexOf('data-action="skip"') < h.indexOf('data-action="fix_readiness"'));
});

test("skipped line reads '1 skipped: Perf Coach Sprint 197 · Show' and Show lists Bring back", () => {
  const sk = [{ repo: "o/a", project: "Perf Coach", sprint: "sprint-197" }];
  const closed = skippedHtml(sk, false).replace(/<[^>]+>/g, "");
  assert.equal(closed, "1 skipped: Perf Coach Sprint 197 · Show");
  const open = skippedHtml(sk, true);
  assert.match(open, /Bring back/); assert.match(open, /data-action="unskip"/);
  assert.equal(skippedHtml([], false), "");
});

test("renderAttention appends skipped line after list and counts exclude skipped", () => {
  let list = "", badge = "";
  renderAttention({ rows: [], count: 0, needs_attention_count: 0, skipped: [{ repo: "o/a", project: "P", sprint: "sprint-1" }] },
    { list: (h) => { list = h; }, summary: () => {}, badge: (t) => { badge = t; } }, Date.now());
  assert.match(list, /1 skipped: P Sprint 1/);
  assert.match(String(badge), /0/);
});
