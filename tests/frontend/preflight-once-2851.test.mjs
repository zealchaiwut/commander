import { test } from "node:test";
import assert from "node:assert/strict";
import { preflightPrime, preflightFor, preflightCacheClear } from "../../apps/dashboard/static/src/sprint-board/preflight-cache.js";

function spy() {
  const urls = [];
  const fn = async (u) => {
    urls.push(u);
    if (u.includes("/api/preflight-batch")) {
      const labels = decodeURIComponent(new URL("http://x" + u).searchParams.get("labels")).split(",");
      return { ok: true, json: async () => Object.fromEntries(labels.map((l) => [l, { warnings: {}, l }])) };
    }
    return { ok: true, json: async () => ({ warnings: {} }) };
  };
  return { urls, fn };
}

test("Plan page with 5 sprints makes exactly one preflight request", async () => {
  preflightCacheClear();
  const { urls, fn } = spy();
  const labels = ["sprint-1", "sprint-2", "sprint-3", "sprint-4", "sprint-5"];
  const origFetch = globalThis.fetch;
  globalThis.fetch = fn;
  try {
    await preflightPrime(labels, "o/r", fn);
    const res = await Promise.all(labels.map((l) => preflightFor(l, "o/r", fn)));
    assert.equal(res.length, 5);
    await preflightPrime(labels, "o/r", fn); // re-render within 60s
  } finally { globalThis.fetch = origFetch; }
  assert.equal(urls.filter((u) => u.includes("preflight")).length, 1, urls.join("\n"));
});
