/** Issue #2908: tab row, Issues link, refresh/live state. */
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

globalThis.document = { addEventListener() {}, getElementById: () => null, querySelectorAll: () => [] };
const nav = await import("../../apps/dashboard/static/src/shell/nav.js");
const { resolveAutoRefreshInterval, headerFreshness } = await import("../../apps/dashboard/static/src/shell/refresh-state.js");
const cache = await import("../../apps/dashboard/static/src/shell/shell-cache.js");

test("tab mapping: Issues is no longer a top-level tab; Deploy/Settings under More", () => {
  assert.equal(nav.topTabFor("sprint-mgmt", "board"), "plan");
  assert.equal(nav.topTabFor("sprint-mgmt", "running"), "run");
  assert.equal(nav.topTabFor("sprint-mgmt", "history"), "history");
  assert.equal(nav.topTabFor("deploy"), "more");
  assert.equal(nav.topTabFor("settings"), "more");
});

test("auto-refresh defaults to 30s; explicit off stays off; junk -> 30", () => {
  assert.equal(resolveAutoRefreshInterval(null), 30);
  assert.equal(resolveAutoRefreshInterval(undefined), 30);
  assert.equal(resolveAutoRefreshInterval("0"), 0);
  assert.equal(resolveAutoRefreshInterval("15"), 15);
  assert.equal(resolveAutoRefreshInterval("7"), 30);
});

test("Live and stale label never shown together", () => {
  assert.deepEqual(headerFreshness("live", "Showing data from 3 min ago"), { showLive: true, staleText: "" });
  assert.deepEqual(headerFreshness("offline", "Showing data from 3 min ago"), { showLive: false, staleText: "Showing data from 3 min ago" });
});

test("setStaleHint suppresses text while chip is live", () => {
  const els = {
    "shell-stale-hint": { textContent: "", hidden: true },
    "proj-live": { getAttribute: () => "live" },
  };
  globalThis.document = { getElementById: (id) => els[id] || null, addEventListener() {} };
  cache.setStaleHint("Showing data from 3 min ago");
  assert.equal(els["shell-stale-hint"].hidden, true);
  assert.equal(els["shell-stale-hint"].textContent, "");
  els["proj-live"].getAttribute = () => "offline";
  cache.setStaleHint("Showing data from 3 min ago");
  assert.equal(els["shell-stale-hint"].hidden, false);
});
