// Behavioural tests for issue #2943 (mobile Plan write actions), mocked fetch only.
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const api = require(new URL("../../apps/dashboard/static/mobile-plan.js", import.meta.url).pathname);

const res = (status, body) => ({ ok: status < 400, status, json: () => Promise.resolve(body), text: () => Promise.resolve(typeof body === "string" ? body : JSON.stringify(body)) });
function harness(routes, { token = "tok" } = {}) {
  const calls = [];
  const fetch = (url, init = {}) => {
    calls.push({ url, method: init.method || "GET", body: init.body ? JSON.parse(init.body) : undefined });
    const key = Object.keys(routes).find(k => url.includes(k));
    if (!key) throw new Error("unexpected url " + url);
    const r = routes[key]; const v = typeof r === "function" ? r(calls.filter(c => c.url.includes(key)).length) : r;
    return Promise.resolve(v);
  };
  const written = [];
  const win = { fetch, commanderMobileToken: {
    getToken: () => token,
    write: (u, i) => { written.push(u); if (!token) return Promise.reject(Object.assign(new Error("Token missing"), { tokenError: true })); return fetch(u, i); } } };
  const msgs = [];
  const a = api.actions(win, () => "o/alpha", t => msgs.push(t));
  return { a, calls, written, msgs };
}
const sse = (...fr) => fr.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join("");

test("AC merge: preview first, then confirm calls complete-after-dispatch with uat_signoff", async () => {
  const h = harness({ "complete-after-dispatch": res(200, { ok: true, sprint_pr: { number: 7 }, uat_tickets: [1, 2] }) });
  const p = await h.a.mergePreview("sprint-3");
  assert.equal(p.fallback, false);
  assert.equal(h.calls[0].body.preview, true);
  assert.match(h.a.previewText(p, "sprint-3"), /PR #7.*2 UAT tickets/);
  assert.equal(h.calls.length, 1); // nothing merged before confirm
  const msg = await h.a.mergeConfirmed("sprint-3", false);
  assert.equal(h.calls[1].body.uat_signoff, true);
  assert.ok(!h.calls[1].body.preview);
  assert.match(msg, /Merged and signed off/);
});

test("AC merge fallback: 409 uses finish-bg, finish-stream, then uat-signoff", async () => {
  const h = harness({
    "complete-after-dispatch": res(409, { detail: "No successful sprint PR" }),
    "finish-bg": res(200, { ok: true }),
    "finish-stream": res(200, sse(["snapshot", { status: "running" }], ["snapshot", { status: "done" }])),
    "uat-signoff": res(200, { closed: 2 }) });
  const p = await h.a.mergePreview("sprint-3");
  assert.equal(p.fallback, true);
  await h.a.mergeConfirmed("sprint-3", true);
  const order = h.calls.map(c => c.url.match(/(finish-bg|finish-stream|uat-signoff)/)?.[1]).filter(Boolean);
  assert.deepEqual(order, ["finish-bg", "finish-stream", "uat-signoff"]);
});

test("AC finish-stream error stops before uat-signoff with readable message", async () => {
  const h = harness({ "finish-bg": res(200, {}), "finish-stream": res(200, sse(["snapshot", { status: "error", error: "git is stuck" }])), "uat-signoff": res(200, {}) });
  await assert.rejects(h.a.mergeConfirmed("sprint-3", true), e => e.userMessage === "git is stuck");
  assert.ok(!h.calls.some(c => c.url.includes("uat-signoff")));
});

test("AC fix readiness calls preflight-fix and reports done", async () => {
  const h = harness({ "preflight-fix": res(200, sse(["log", "Filling AC for #4"], ["done", { filled: 1, errors: [] }])) });
  const m = await h.a.fixReadiness("sprint-6");
  assert.equal(m, "Readiness updated.");
  assert.match(h.calls[0].url, /preflight-fix\?project=o%2Falpha/);
  assert.ok(h.msgs.includes("Fixing readiness…"));
});

test("AC retry failed calls retry-child and shows resulting state", async () => {
  const h = harness({ "retry-child": res(200, { child_label: "sprint-2.1", tickets: [9, 10] }) });
  const m = await h.a.retryFailed("sprint-2");
  assert.equal(h.calls[0].body.project, "o/alpha");
  assert.match(m, /Moved 2 tickets to Sprint 2\.1/);
});

test("AC errors are human-readable, never raw status codes", async () => {
  for (const [route, fn] of [["preflight-fix", a => a.fixReadiness("s-1")], ["retry-child", a => a.retryFailed("s-1")],
    ["complete-after-dispatch", a => a.mergePreview("s-1").then(p => p.fallback ? Promise.reject(Object.assign(new Error(), { userMessage: "x" })) : 0)],
    ["finish-bg", a => a.mergeConfirmed("s-1", true)]]) {
    const status = route === "complete-after-dispatch" ? 500 : 502;
    const h = harness({ [route]: res(status, { detail: String(status) }) });
    await assert.rejects(fn(h.a), e => e.userMessage && !/\b(500|502)\b/.test(e.userMessage) && e.userMessage.length > 8, route);
  }
  const h = harness({ "uat-signoff": res(500, {}), "finish-bg": res(200, {}), "finish-stream": res(200, sse(["snapshot", { status: "done" }])) });
  await assert.rejects(h.a.mergeConfirmed("s-1", true), e => !/500/.test(e.userMessage));
});

test("AC write calls go through token prompt wrapper; missing token message surfaces", async () => {
  const h = harness({ "retry-child": res(200, { child_label: "s-1.1", tickets: [] }) });
  await h.a.retryFailed("s-1");
  assert.equal(h.written.length, 1);
  const h2 = harness({ "retry-child": res(200, {}) }, { token: "" });
  await assert.rejects(h2.a.retryFailed("s-1"), e => e.tokenError && e.message === "Token missing");
  assert.equal(h2.calls.length, 0);
});
