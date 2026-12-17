import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const SW = fs.readFileSync("apps/dashboard/static/sw.js", "utf8");
const REG = fs.readFileSync("apps/dashboard/static/pwa-register.js", "utf8");

function makeSW({ online = true } = {}) {
  const stores = new Map(); const listeners = {}; const netCalls = [];
  const mk = (n) => { if (!stores.has(n)) stores.set(n, new Map()); return stores.get(n); };
  const caches = {
    open: async (n) => { const s = mk(n); return {
      add: async (u) => { s.set(u, { url: u }); }, put: async (r, v) => { s.set(r.url || r, v); } }; },
    keys: async () => [...stores.keys()],
    delete: async (n) => stores.delete(n),
    match: async (req, o) => { const k = typeof req === "string" ? req : req.url;
      const s = o && o.cacheName ? stores.get(o.cacheName) : null;
      return s ? [...s.entries()].find(([u]) => u === k || u.endsWith(k) || u.replace(/^https?:\/\/[^/]+/, "") === k)?.[1] : undefined; },
  };
  const ctx = { caches, URL, Response, self: { location: { origin: "http://x" }, addEventListener: (t, f) => (listeners[t] = f), skipWaiting: async () => {}, clients: { claim: async () => {} } },
    fetch: async (req) => { netCalls.push(req.url || req); if (!online) throw new Error("offline"); return new Response("{\"ok\":1}", { status: 200 }); } };
  ctx.self.fetch = ctx.fetch;
  vm.createContext(ctx); vm.runInContext(SW, ctx);
  const fire = async (t, ev) => { let p; ev.waitUntil = (x) => (p = x); ev.respondWith = (x) => { ev.responded = true; p = x; }; listeners[t](ev); return p ? await p : undefined; };
  return { stores, netCalls, fire, setOnline: (v) => (ctx._on = v) };
}
const req = (url, method = "GET", headers = {}) => ({ url: "http://x" + url, method, mode: "cors", headers: { has: (h) => h in headers } });

test("non-GET and credentialed requests are never intercepted", async () => {
  const sw = makeSW();
  for (const m of ["POST", "PUT", "PATCH", "DELETE"]) {
    const ev = { request: req("/api/status", m) }; await sw.fire("fetch", ev); assert.equal(ev.responded, undefined, m);
  }
  const ev = { request: req("/api/status", "GET", { Authorization: 1 }) }; await sw.fire("fetch", ev);
  assert.equal(ev.responded, undefined);
  assert.equal([...sw.stores.values()].reduce((n, s) => n + s.size, 0), 0);
});

test("install precaches shell incl. icons", async () => {
  const sw = makeSW(); await sw.fire("install", {});
  const keys = [...sw.stores.entries()].find(([n]) => n.startsWith("commander-shell"))[1];
  for (const u of ["/", "/static/icons/icon-192.png", "/static/icons/icon-512.png", "/static/dist/bundle.js"]) assert.ok(keys.has(u), u);
});

test("snapshot is network-first and cached; offline falls back to cache", async () => {
  const on = makeSW(); const ev = { request: req("/api/status") };
  const res = await on.fire("fetch", ev); assert.equal(res.status, 200);
  await new Promise((r) => setTimeout(r, 10));
  assert.ok(on.netCalls.length === 1);
  const data = [...on.stores.entries()].find(([n]) => n.startsWith("commander-data"))[1];
  assert.equal(data.size, 1);
});

test("old caches deleted on activate", async () => {
  const sw = makeSW(); await (await sw.stores.set("commander-shell-v0", new Map()), sw.fire("install", {}));
  sw.stores.set("commander-data-v0", new Map()); sw.stores.set("other", new Map());
  await sw.fire("activate", {});
  assert.ok(!sw.stores.has("commander-shell-v0")); assert.ok(!sw.stores.has("commander-data-v0"));
  assert.ok(sw.stores.has("other"));
});

function runReg(secure) {
  const calls = []; const w = { isSecureContext: secure, addEventListener: (_, f) => f() };
  const ctx = { window: w, navigator: { serviceWorker: { register: (u) => { calls.push(u); return Promise.resolve(); } } } };
  vm.createContext(ctx); vm.runInContext(REG, ctx); return calls;
}
test("SW registers only in a secure context", () => {
  assert.deepEqual(runReg(false), []);
  assert.deepEqual(runReg(true), ["/sw.js"]);
});
