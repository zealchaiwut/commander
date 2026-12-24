// Behavioural tests for issue #3068: desktop API-token dialog via the shared fetch gate.
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const api = require(new URL("../../apps/dashboard/static/mobile-token.js", import.meta.url).pathname);

function env({ stored, valid = "good", answers = ["good"] } = {}) {
  const store = new Map(stored ? [[api.TOKEN_KEY, stored]] : []);
  const calls = []; const logs = []; let dialogs = 0; let html = ""; let errText = "";
  const answersQ = [...answers];
  const mkRoot = () => {
    const input = { value: "", focus() {} }; const err = { set textContent(v) { errText = v; } };
    const l = {};
    const root = { setAttribute() {}, set innerHTML(h) { this.html = h; }, addEventListener(t, f) { l[t] = f; }, remove() {},
      querySelector: (s) => (s === ".mtk-err" ? err : input),
      async step() { const a = answersQ.shift(); if (a === null) { l.click({ target: { closest: () => ({ getAttribute: () => "cancel" }) } }); return; }
        input.value = a; l.click({ target: { closest: () => ({ getAttribute: () => "save" }) } }); } };
    return root;
  };
  const doc = { head: { appendChild() {} }, getElementById: () => null,
    body: { appendChild(r) { dialogs++; html += r.html; const loop = async () => { while (answersQ.length && !r.gone) { await r.step(); await new Promise((x) => setTimeout(x, 5)); } }; r.remove = () => { r.gone = true; }; setTimeout(loop, 0); } },
    createElement: (t) => (t === "style" ? {} : mkRoot()) };
  const win = { localStorage: { getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, v), removeItem: (k) => store.delete(k) },
    Headers, URL, location: { href: "http://x/", origin: "http://x" },
    fetch: (u, o) => { const h = new Headers((o && o.headers) || undefined); const a = h.get("Authorization"); calls.push({ u: String(u), a });
      return Promise.resolve({ status: a === "Bearer " + valid ? 200 : 401, ok: a === "Bearer " + valid }); } };
  const t = api.create(win, doc); t.install();
  return { t, win, store, calls, get dialogs() { return dialogs; }, get html() { return html; }, get err() { return errText; } };
}

test("401 on desktop write opens dialog, saves, reruns once", async () => {
  const e = env();
  const r = await e.win.fetch("/api/sprints/x/fix-readiness", { method: "POST" });
  assert.equal(r.status, 200);
  assert.equal(e.dialogs, 1);
  assert.match(e.html, /API token required/); assert.match(e.html, /type="password"/);
  assert.match(e.html, /Save and continue/); assert.match(e.html, /Cancel/);
  assert.equal(e.store.get("commander_api_token"), "good");
  assert.equal(e.calls.filter((c) => c.a === "Bearer good").length, 1);
});

test("wrong token shows Token invalid and is not kept", async () => {
  const e = env({ answers: ["bad", "good"] });
  const r = await e.win.fetch("/api/x", { method: "DELETE" });
  assert.equal(r.status, 200);
  // after the wrong attempt the dialog stayed open and showed the message
  assert.ok(e.calls.some((c) => c.a === "Bearer bad"));
  assert.equal(e.store.get("commander_api_token"), "good");
});

test("only wrong token then cancel: nothing stored, no raw 401", async () => {
  const e = env({ answers: ["bad", null] });
  await assert.rejects(e.win.fetch("/api/x", { method: "POST" }), (err) => !/401/.test(err.message) && /API token required/.test(err.message));
  assert.equal(e.store.has("commander_api_token"), false);
  assert.equal(e.err, "Token invalid");
});

test("reads never prompt; non-api writes never prompt", async () => {
  const e = env();
  const r = await e.win.fetch("/api/x");
  assert.equal(r.status, 401); assert.equal(e.dialogs, 0);
  await e.win.fetch("/other", { method: "POST" }); assert.equal(e.dialogs, 0);
});

test("token never in URL or dialog markup; clear removes it", async () => {
  const e = env();
  await e.win.fetch("/api/x", { method: "POST" });
  assert.ok(e.calls.every((c) => !c.u.includes("good")));
  assert.ok(!e.html.includes("good"));
  assert.equal(e.t.hasToken(), true);
  e.t.clearToken(); assert.equal(e.t.hasToken(), false);
});
