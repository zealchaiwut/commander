// Behavioural tests for issue #2981 (mobile Dispatch sheet). Fake DOM + fetch spy; no live HTTP.
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const api = require(new URL("../../apps/dashboard/static/mobile-dispatch.js", import.meta.url).pathname);

function mk({ mobile = true, respond, mode = "overnight", signoff = true } = {}) {
  const calls = [], stubs = {};
  const stub = (s) => (stubs[s] ||= { textContent: "", hidden: true, disabled: false, innerHTML: "", value: "", checked: false, focus() {}, classList: { toggle() {} } });
  stubs['input[name="mds-mode"]:checked'] = { value: mode, focus() {} };
  stubs['input[name="mds-signoff"]'] = { checked: signoff };
  const toasts = [];
  const root = { innerHTML: "", querySelector: stub, querySelectorAll: () => [], addEventListener() {}, remove() { root.removed = true; } };
  const doc = {
    activeElement: null, head: { appendChild() {} }, getElementById: () => null, addEventListener() {}, removeEventListener() {},
    body: { classList: { add() {}, remove() {} }, style: {}, appendChild(n) { if (n.className === "mds-toast") toasts.push(n.textContent); } },
    createElement: (t) => (t === "div" ? Object.assign(root.created ? { className: "", setAttribute() {}, textContent: "" } : root, {}) : { }),
  };
  // first div is the root, later divs are toasts
  let n = 0; doc.createElement = (tag) => (tag === "style" ? { } : n++ === 0 ? root : { className: "", setAttribute() {}, textContent: "", parentNode: null });
  root.setAttribute = () => {};
  const fetchFn = async (url, opts) => {
    calls.push({ url, opts });
    if (/preflight/.test(url)) return { ok: true, json: async () => ({ sprint_readiness: { ticket_count: 2, checks: [{ ok: true, text: "All good" }] } }) };
    return respond();
  };
  const win = { matchMedia: () => ({ matches: mobile }), fetch: fetchFn, setTimeout: () => 0, commanderStatus: null, commanderMobileToken: null };
  win.fetch.bind = () => fetchFn;
  return { sheet: api.create(win, doc), calls, toasts, root, stubs };
}
const post = (c) => c.calls.find((x) => /dispatch$/.test(x.url));

test("AC default mode Overnight, merge and sign-off are separate choices in markup (#3087)", () => {
  const html = api.sheetHtml({ sprint: "sprint-9" }, { mode: "overnight", merge: true, signoff: false, pf: null, status: {}, running: null, ctx: { sprint: "sprint-9" } });
  assert.match(html, /value="overnight" checked/);
  assert.doesNotMatch(html, /value="once" checked/);
  assert.match(html, /name="mds-merge" checked/);
  assert.match(html, /Merge into develop when green/);
  assert.match(html, /Also sign off UAT without me/);
  assert.doesNotMatch(html, /name="mds-signoff" checked/);
  for (const r of ["m.dispatch-sheet", "m.dispatch-preflight", "m.dispatch-mode", "m.dispatch-signoff", "m.dispatch-confirm"]) assert.ok(html.includes(r));
});

test("AC toggle and mode go into the dispatch payload", async () => {
  const t = mk({ mode: "once", signoff: false, respond: async () => ({ ok: true, json: async () => ({ status: "started" }) }) });
  t.sheet.open({ sprint: "sprint-9", repo: "o/r" });
  await t.sheet.submit();
  const body = JSON.parse(post(t).opts.body);
  assert.equal(body.mode, "once"); assert.equal(body.signoff, false); assert.equal(body.repo, "o/r");
});

test("AC idle dispatch starts run, closes sheet", async () => {
  const t = mk({ respond: async () => ({ ok: true, json: async () => ({ status: "started" }) }) });
  t.sheet.open({ sprint: "sprint-9", repo: "o/r" });
  assert.equal(await t.sheet.submit(), true);
  assert.equal(t.root.removed, true);
  assert.equal(t.sheet.state(), null);
  assert.equal(JSON.parse(post(t).opts.body).mode, "overnight");
});

test("AC running project queues: 'Queued after Sprint N'", async () => {
  const t = mk({ respond: async () => ({ ok: true, json: async () => ({ status: "queued", queued_after: "sprint-1053" }) }) });
  t.sheet.open({ sprint: "sprint-1054", repo: "o/r" });
  await t.sheet.submit();
  assert.deepEqual(t.toasts, ["Queued after Sprint 1053"]);
});

test("AC 409 never shown raw", async () => {
  const t = mk({ respond: async () => ({ ok: false, status: 409, json: async () => ({ detail: "409 Conflict: already running" }) }) });
  t.sheet.open({ sprint: "sprint-9", repo: "o/r" });
  assert.equal(await t.sheet.submit(), false);
  const err = t.stubs[".mds-err"].textContent;
  assert.ok(err && !/409|conflict/i.test(err));
});

test("AC dismiss closes without dispatching", () => {
  const t = mk({ respond: async () => { throw new Error("no"); } });
  t.sheet.open({ sprint: "sprint-9", repo: "o/r" });
  t.sheet.close();
  assert.equal(t.root.removed, true);
  assert.equal(post(t), undefined);
});

test("AC not opened on desktop widths", () => {
  const t = mk({ mobile: false, respond: async () => ({}) });
  assert.equal(t.sheet.open({ sprint: "sprint-9", repo: "o/r" }), null);
  assert.equal(t.calls.length, 0);
});

test("AC ICA slots + usage line", () => {
  const l = api.slotsLine({ ica_slots: { provider: "ica", cap: 4, in_use: [1] }, usage: { providers: { subscription: { pct: 41.6 } } } });
  assert.deepEqual(l, ["ICA · 3 of 4 slots free", "Subscription 42%"]);
});
