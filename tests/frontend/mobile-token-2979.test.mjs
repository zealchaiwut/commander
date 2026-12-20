// Behavioural tests for issue #2979 (mobile token prompt on write actions).
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const api = require(new URL("../../apps/dashboard/static/mobile-token.js", import.meta.url).pathname);

function fake({ stored, answers = ["tok"], respond = () => ({ status: 200, ok: true }) } = {}) {
  const store = new Map(stored ? [[api.TOKEN_KEY, stored]] : []);
  const fetchCalls = []; const notes = []; let prompts = 0;
  const mkRoot = () => {
    const input = { value: "", focus() {} }; const l = {};
    return { setAttribute() {}, set innerHTML(h) { this.html = h; }, addEventListener(t, f) { l[t] = f; }, remove() {},
      querySelector: (s) => (s === ".mtk-note" ? { set textContent(v) { notes.push(v); } } : input),
      _click(act, v) { input.value = v || ""; l.click({ target: { closest: () => ({ getAttribute: () => act }) } }); } };
  };
  const doc = { head: { appendChild() {} }, getElementById: () => null,
    body: { appendChild(r) { const a = answers[prompts++]; queueMicrotask(() => (a == null ? r._click("cancel") : r._click("save", a))); } },
    createElement: (t) => (t === "style" ? {} : mkRoot()) };
  const win = { localStorage: { getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, v), removeItem: (k) => store.delete(k) },
    Headers, fetch: (u, o) => { fetchCalls.push({ u, o }); return Promise.resolve(respond(fetchCalls.length)); } };
  return { t: api.create(win, doc), store, fetchCalls, notes, get prompts() { return prompts; } };
}
const post = { method: "POST" };

test("no token: prompt, no request until saved, then retried once with Bearer header", async () => {
  const f = fake();
  await f.t.write("/api/x", post);
  assert.equal(f.prompts, 1); assert.equal(f.fetchCalls.length, 1);
  assert.equal(f.fetchCalls[0].o.headers.get("Authorization"), "Bearer tok");
  assert.equal(f.store.get("commander_api_token"), "tok");
  assert.ok(!f.fetchCalls[0].u.includes("tok"));
});
test("valid stored token (e.g. after reload): no prompt", async () => {
  const f = fake({ stored: "abc" });
  await f.t.write("/api/x", post);
  assert.equal(f.prompts, 0);
});
test("cancel or empty save: exact missing message, no request", async () => {
  for (const answers of [[null], [""]]) {
    const f = fake({ answers });
    await assert.rejects(f.t.write("/api/x", post), (e) => e.message === "API token missing. Add your token to make changes." && e.tokenError);
    assert.equal(f.fetchCalls.length, 0);
  }
});
for (const status of [401, 403]) {
  test(`${status}: token cleared, invalid message shown, prompt reopened`, async () => {
    const f = fake({ stored: "bad", answers: [null], respond: () => ({ status, ok: false }) });
    await assert.rejects(f.t.write("/api/x", post), (e) => e.message === "API token invalid. Enter a valid token and try again.");
    assert.equal(f.store.has("commander_api_token"), false);
    assert.equal(f.prompts, 1);
    assert.deepEqual(f.notes, ["API token invalid. Enter a valid token and try again."]);
  });
}
test("401 then valid token: retried once and stored", async () => {
  const f = fake({ stored: "bad", answers: ["good"], respond: (n) => (n === 1 ? { status: 401, ok: false } : { status: 200, ok: true }) });
  const r = await f.t.write("/api/x", post);
  assert.equal(r.status, 200); assert.equal(f.fetchCalls.length, 2);
  assert.equal(f.store.get("commander_api_token"), "good");
});
test("read-only: no prompt at load", () => {
  const f = fake(); assert.equal(f.prompts, 0); assert.equal(f.t.getToken(), "");
});
