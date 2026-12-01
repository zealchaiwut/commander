// Issue #2404: the injected fetch patch must add the Bearer header for both
// (url, opts) calls and Request objects, and never overwrite an existing one.
// No network: the "native" fetch is a spy and the script is generated locally.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import vm from "node:vm";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const py = process.env.COMMANDER_PYTHON || "/Users/zeal-server/dev/commander/prd/venv/bin/python";

function scriptSource() {
  const html = execFileSync(
    py,
    ["-c", "import sys; sys.path.insert(0,'apps/dashboard'); from routers.auth import inject_auth_script as f; print(f('<head></head>'))"],
    { cwd: root, encoding: "utf8", env: { ...process.env, DB_PATH: process.env.DB_PATH || "/tmp/fetch-auth-2404.db" } },
  );
  return html.replace(/^[\s\S]*?<script>/, "").replace(/<\/script>[\s\S]*$/, "");
}

function patched(token) {
  const calls = [];
  const store = new Map(token ? [["commander_api_token", token]] : []);
  const ctx = {
    Headers, Request, Object,
    localStorage: { getItem: (k) => (store.has(k) ? store.get(k) : null), setItem() {}, removeItem() {} },
    fetch: async (u, o) => { calls.push({ u, o }); return {}; },
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  vm.runInContext(scriptSource(), ctx);
  return { fetch: ctx.fetch, calls };
}

const hdr = (call, name) => new Headers(call.o && call.o.headers).get(name);

test("(url, opts) POST gets Bearer header", async () => {
  const { fetch, calls } = patched("tok");
  await fetch("/api/x", { method: "POST", headers: { "Content-Type": "application/json" } });
  assert.equal(hdr(calls[0], "Authorization"), "Bearer tok");
  assert.equal(hdr(calls[0], "Content-Type"), "application/json");
});

test("Request object POST gets Bearer header and keeps its headers", async () => {
  const { fetch, calls } = patched("tok");
  const req = new Request("http://localhost/api/x", { method: "POST", headers: { "X-Foo": "bar" }, body: "{}" });
  await fetch(req);
  assert.equal(calls[0].u, req);
  assert.equal(hdr(calls[0], "Authorization"), "Bearer tok");
  assert.equal(hdr(calls[0], "X-Foo"), "bar");
});

test("Request-like plain object is treated as a Request", async () => {
  const { fetch, calls } = patched("tok");
  await fetch({ url: "/api/x", method: "DELETE", headers: new Headers() });
  assert.equal(hdr(calls[0], "Authorization"), "Bearer tok");
});

test("existing Authorization is never overwritten (opts and Request)", async () => {
  const { fetch, calls } = patched("tok");
  await fetch("/api/x", { method: "POST", headers: { authorization: "Bearer mine" } });
  assert.equal(hdr(calls[0], "Authorization"), "Bearer mine");
  const req = new Request("http://localhost/api/x", { method: "PUT", headers: { Authorization: "Bearer theirs" }, body: "x" });
  await fetch(req);
  assert.equal(hdr(calls[1], "Authorization"), "Bearer theirs");
});

test("GET (string or Request) and no-token calls are left untouched", async () => {
  const { fetch, calls } = patched("tok");
  await fetch("/api/x");
  await fetch(new Request("http://localhost/api/x"));
  assert.equal(hdr(calls[0], "Authorization"), null);
  assert.equal(hdr(calls[1], "Authorization"), null);
  const none = patched(null);
  await none.fetch(new Request("http://localhost/api/x", { method: "POST", body: "x" }));
  assert.equal(hdr(none.calls[0], "Authorization"), null);
});
