/** Issue #3073: never show another project's data while loading. No live HTTP. */
import test from "node:test";
import assert from "node:assert/strict";
import * as C from "../../apps/dashboard/static/src/shell/shell-cache.js";
import { initResync } from "../../apps/dashboard/static/src/shell/resync.js";

const mem = () => { const m = {}; return { getItem: (k) => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = String(v); }, removeItem: (k) => { delete m[k]; } }; };

test("AC1 header cached for A is ignored on B's URL, used on A's", () => {
  const st = mem();
  C.cacheWrite(C.CACHE_KEYS.header, { slug: "viral-radar", repo: "o/viral-radar" }, 1, st);
  const seenB = [], seenA = [];
  C.renderFromCache({ header: (p) => seenB.push(p) }, st, "perf-coach");
  assert.deepEqual(seenB, []);
  C.renderFromCache({ header: (p) => seenA.push(p) }, st, "viral-radar");
  assert.equal(seenA.length, 1);
});

test("AC4 resync click with unknown project makes no write call; known project does", async () => {
  const calls = [];
  let proj = "";
  const listeners = {};
  const button = { disabled: false, textContent: "Resync", setAttribute() {}, removeAttribute() {}, addEventListener: (e, f) => { listeners[e] = f; } };
  initResync({
    button, line: null, getProject: () => proj, inline: true,
    fetchFn: async (u) => { calls.push(u); return { ok: true, json: async () => ({}), headers: { get: () => null } }; },
    toast() {}, reload: async () => {}, setIntervalFn: () => 0,
  });
  listeners.click();
  await new Promise((r) => setTimeout(r, 10));
  assert.deepEqual(calls, []);
  proj = "o/perf-coach";
  listeners.click();
  await new Promise((r) => setTimeout(r, 10));
  assert.ok(calls.some((u) => u.includes("project=o%2Fperf-coach")));
});

test("AC3/AC5 load A, switch to B with slow responses: A's late response is dropped", async () => {
  const el = { innerHTML: "", querySelector: () => null, classList: { contains: () => false } };
  globalThis.document = { getElementById: () => el, querySelector: () => null, querySelectorAll: () => [], addEventListener() {} };
  globalThis.window = globalThis;
  globalThis._slug = "viral-radar";
  const pending = [];
  globalThis.fetch = (u) => new Promise((res) => pending.push({ u, res }));
  const H = await import("../../apps/dashboard/static/src/sprint-board/history.js");
  H._histResetLedgerCache();
  const load = H._histLoadLedger("o/viral-radar", { background: true });
  await new Promise((r) => setTimeout(r, 5));
  assert.ok(pending.length >= 2);
  H._histResetLedgerCache(); // user switched to project B
  const body = (o) => ({ ok: true, json: async () => o });
  for (const p of pending) {
    if (p.u.includes("/history?")) p.res(body({ sprints: [{ label: "sprint-A", project: "o/viral-radar" }], needs_attention_count: 7 }));
    else p.res(body({ all: 9, needs_attention: 7 }));
  }
  await load;
  assert.deepEqual(globalThis._histLedgerData, []);
  assert.equal(H._histServerAttentionCount(), null);
});
