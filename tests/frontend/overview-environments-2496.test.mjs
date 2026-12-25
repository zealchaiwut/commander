import test from "node:test";
import assert from "node:assert/strict";
import { loadEnvironments, driftInfo, rowHtml } from "../../apps/dashboard/static/src/overview/environments.js";

function root() {
  const host = { innerHTML: "", setAttribute() {}, removeAttribute() {} };
  return { host, querySelector: (s) => (s === '[data-ref="overview.environments"]' ? host : null) };
}
const card = (project, env, extra = {}) => ({ project, env, branch: "main", git_sha: "abcdef1234567", port: 8000, host: "local", commits_behind: 0, ...extra });
const fx = (cards, states = {}, failFor = []) => async (u) => {
  if (u === "/api/deploy/overview") return { environments: cards };
  const m = u.match(/projects\/([^/]+)\/environments\/([^/]+)\/run-state/);
  if (!m) throw new Error("unexpected " + u);
  if (failFor.includes(m[1])) throw new Error("boom");
  return { state: states[m[1] + "/" + m[2]] || "running" };
};

test("prd+uat row per project with branch, short sha, status, port, drift", async () => {
  const r = root();
  await loadEnvironments(r, fx([card("a", "uat"), card("a", "prd", { commits_behind: 3 }), card("b", "prd"), card("b", "uat")]));
  assert.equal((r.host.innerHTML.match(/overview\.environments\.row/g) || []).length, 4);
  assert.ok(r.host.innerHTML.includes("abcdef12"));
  assert.ok(!r.host.innerHTML.includes("abcdef1234567"));
  assert.ok(r.host.innerHTML.includes("3 behind"));
  assert.ok(r.host.innerHTML.includes("In sync"));
  assert.ok(r.host.innerHTML.indexOf('data-env="prd"') < r.host.innerHTML.indexOf('data-env="uat"'));
});
test("drift: 0 in sync, uncomputable -> dash and row renders", async () => {
  assert.equal(driftInfo(0).text, "In sync");
  assert.equal(driftInfo(null).text, "—");
  assert.equal(driftInfo(undefined).text, "—");
  assert.ok(rowHtml(card("a", "prd", { commits_behind: null }), "running").includes("—"));
});
test("status text label with distinct styling", async () => {
  const run = rowHtml(card("a", "prd"), "running"), stop = rowHtml(card("a", "prd"), "stopped"), unk = rowHtml(card("a", "prd"), undefined);
  assert.ok(run.includes("Running") && stop.includes("Stopped") && unk.includes("Unknown"));
  const bg = (h) => h.match(/background:(#\w+|var\(--[\w-]+\))/)[0];
  assert.notEqual(bg(run), bg(stop));
  assert.notEqual(bg(stop), bg(unk));
});
test("loading state shown first, empty state, error state", async () => {
  const r = root(); let seen;
  const p = loadEnvironments(r, async (u) => { seen = r.host.innerHTML; return { environments: [] }; });
  await p;
  assert.match(seen, /ld-shimmer/); // #3103: loading is a shimmer skeleton
  assert.match(r.host.innerHTML, /No projects/);
  const r2 = root();
  await loadEnvironments(r2, async () => { throw new Error("down"); });
  assert.match(r2.host.innerHTML, /Could not load environments/);
});
test("one project's env failure does not block other rows", async () => {
  const r = root();
  await loadEnvironments(r, fx([card("bad", "prd"), card("good", "prd")], {}, ["bad"]));
  assert.ok(r.host.innerHTML.includes('data-project="bad"'));
  assert.ok(r.host.innerHTML.includes('data-project="good"'));
  assert.ok(/data-project="bad"[^]*?data-status="unknown"/.test(r.host.innerHTML));
  assert.ok(/data-project="good"[^]*?data-status="running"/.test(r.host.innerHTML));
});
