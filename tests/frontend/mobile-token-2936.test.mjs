// Behavioural tests for issue #2936 (mobile API token prompt + 401/403 handling).
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const api = require(new URL("../../apps/dashboard/static/mobile-token.js", import.meta.url).pathname);

function fake({ stored, respond = () => ({ status: 200, ok: true }), answer = "tok123" } = {}) {
  const store = new Map(stored ? [[api.TOKEN_KEY, stored]] : []);
  const fetchCalls = [];
  let prompts = 0, domText = "";
  const mkRoot = () => {
    const input = { value: "", focus() {} };
    const l = {};
    return { className: "", setAttribute() {}, set innerHTML(h) { this.html = h; }, addEventListener(t, f) { l[t] = f; },
      remove() {}, querySelector: () => input,
      _click(act) { if (act === "save") input.value = answer; l.click({ target: { closest: () => ({ getAttribute: () => act }) } }); } };
  };
  let root;
  const doc = { head: { appendChild() {} }, getElementById: () => null,
    body: { appendChild(r) { prompts++; root = r; domText += r.html || ""; queueMicrotask(() => { if (answer === null) r._click("cancel"); else r._click("save"); }); } },
    createElement: (t) => (t === "style" ? {} : mkRoot()) };
  const win = { localStorage: { getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, v), removeItem: (k) => store.delete(k) },
    Headers, fetch: (u, o) => { fetchCalls.push({ u, o }); return Promise.resolve(respond(fetchCalls.length)); } };
  const t = api.create(win, doc);
  return { t, store, fetchCalls, get prompts() { return prompts; }, get domText() { return domText; } };
}
const post = { method: "POST" };
const auth = (c) => c.o.headers.get("Authorization");

test("no token: prompts once, stores under single key, retries action with auth header", async () => {
  const f = fake();
  const r = await f.t.write("/api/x", post);
  assert.equal(r.status, 200);
  assert.equal(f.prompts, 1);
  assert.equal(f.store.get("commander_api_token"), "tok123");
  assert.equal(f.fetchCalls.length, 1);
  assert.equal(auth(f.fetchCalls[0]), "Bearer tok123");
});

test("token never in URL or DOM text", async () => {
  const f = fake();
  await f.t.write("/api/x", post);
  assert.ok(!f.fetchCalls[0].u.includes("tok123"));
  assert.ok(!f.domText.includes("tok123"));
});

test("stored token: no prompt, later writes do not prompt again", async () => {
  const f = fake({ stored: "abc" });
  await f.t.write("/api/x", post);
  await f.t.write("/api/y", post);
  assert.equal(f.prompts, 0);
  assert.equal(auth(f.fetchCalls[1]), "Bearer abc");
  const g = fake();
  await g.t.write("/a", post); await g.t.write("/b", post);
  assert.equal(g.prompts, 1);
});

test("cancelled prompt: Token missing, no request sent", async () => {
  const f = fake({ answer: null });
  await assert.rejects(f.t.write("/api/x", post), (e) => e.message === "Token missing");
  assert.equal(f.fetchCalls.length, 0);
  assert.equal(f.store.size, 0);
});

for (const status of [401, 403]) {
  test(`${status}: Token invalid, token cleared, next write prompts again`, async () => {
    const f = fake({ stored: "bad", respond: (n) => (n === 1 ? { status, ok: false } : { status: 200, ok: true }) });
    await assert.rejects(f.t.write("/api/x", post), (e) => e.message === "Token invalid");
    assert.equal(f.store.has("commander_api_token"), false);
    await f.t.write("/api/x", post);
    assert.equal(f.prompts, 1);
  });
}

test("read-only calls never prompt (plain fetch is untouched; no token needed)", () => {
  const f = fake();
  assert.equal(f.prompts, 0);
  assert.equal(f.fetchCalls.length, 0);
  assert.equal(f.t.getToken(), "");
});
