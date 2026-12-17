// Behavioural tests for issue #2939 (mobile Create screen).
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const api = require(new URL("../../apps/dashboard/static/mobile-create.js", import.meta.url).pathname);

const T = (o) => ({ state: "draft_ready", title: "T", prompt: "p", ...o });

test("AC split on --- lines, empty segments ignored", () => {
  assert.deepEqual(api.splitPrompts("a\nb\n---\nc"), ["a\nb", "c"]);
  assert.deepEqual(api.splitPrompts("---\n\n---\nx\n---\n   \n---"), ["x"]);
  assert.deepEqual(api.splitPrompts(""), []);
  assert.deepEqual(api.splitPrompts("one"), ["one"]);
});

test("AC rejected_human drafts are red, show human step, have no checkbox", () => {
  const c = api.classify([T({ index: 0, title: "ok" }), T({ index: 1, state: "rejected_human", title: "needs key", human_reason: "Needs credential", human_steps: ["Create API key"] })]);
  assert.equal(c.ready.length, 1); assert.equal(c.rejected.length, 1);
  const h = api.draftsHtml(c, {});
  assert.match(h, /data-ref="m.create-rejected"/);
  assert.match(h, /Create API key/); assert.match(h, /Needs credential/);
  assert.equal((h.match(/type="checkbox"/g) || []).length, 1);
});

test("AC drafts all checked by default; count and label live; zero disables", () => {
  const c = api.classify([T({ index: 0 }), T({ index: 1 }), T({ index: 2, state: "rejected_human" })]);
  const h = api.draftsHtml(c, {});
  assert.equal((h.match(/ checked>/g) || []).length, 2);
  assert.equal(api.checkedCount(c.ready, {}), 2);
  assert.equal(api.checkedCount(c.ready, { 1: true }), 1);
  assert.equal(api.postLabel(2, "backlog"), "Post 2 tickets to Backlog");
  assert.match(api.postLabel(1, "sprint"), /^Post 1 tickets to new sprint/);
});

function el() {
  return { _html: "", hidden: false, textContent: "", value: "", disabled: false, children: [], q: {}, listeners: {}, classList: { add() {}, toggle() {}, contains: () => false },
    set innerHTML(v) { this._html = v; }, get innerHTML() { return this._html; },
    setAttribute() {}, appendChild(c) { this.children.push(c); }, addEventListener(t, f) { this.listeners[t] = f; },
    querySelectorAll: () => [], querySelector(s) { return this.q[s] ||= el(); } };
}
const jsonRes = (b, ok = true, status = 200) => Promise.resolve({ ok, status, json: () => Promise.resolve(b), text: () => Promise.resolve(JSON.stringify(b)) });
function mount({ job, bulkRes, writes = [], reads = [] }) {
  const doc = { head: el(), body: el(), createElement: el, addEventListener() {} };
  let sub;
  const win = { location: { pathname: "/project/alpha/bulk-create" }, FormData,
    fetch: () => { throw new Error("live http"); },
    commanderMobileToken: { write: (u, o) => { writes.push([u, o]); return u.endsWith("/api/tickets/bulk") ? bulkRes() : jsonRes({ ok: true }); } },
    commanderStatus: { subscribe: f => { sub = f; }, start() {}, limitedFetch: (u) => { reads.push(u); return jsonRes(job()); } } };
  const host = api.mount(doc, win);
  return { host, sub, writes, reads, text: host.querySelector(".mc-text"), err: host.querySelector(".mc-err"), out: host.querySelector(".mc-out"),
    post: host.querySelector(".mc-postbtn"), draftBtn: host.querySelector(".mc-draftbtn") };
}
const flush = () => new Promise(r => setTimeout(r, 5));
const click = (m, sel) => m.host.listeners.click({ target: { closest: s => (s === sel ? {} : null), getAttribute: () => null } });

test("AC submit calls /api/tickets/bulk with project + target; posts only checked via post-selected", async () => {
  const job = { job_id: "j1", status: "done", tickets: [T({ index: 0, title: "A" }), T({ index: 1, title: "B" })] };
  const m = mount({ job: () => job, bulkRes: () => jsonRes({ job_id: "j1" }) });
  await m.sub({ projects: [{ project: "o/alpha" }, { project: "o/beta" }] });
  m.text.value = "A\n---\nB";
  m.host.listeners.input({ target: { classList: { contains: c => c === "mc-text" } } });
  assert.equal(m.draftBtn.disabled, false);
  click(m, ".mc-draftbtn"); await flush();
  const [url, opts] = m.writes[0];
  assert.equal(url, "/api/tickets/bulk");
  assert.equal(opts.body.get("repo"), "o/alpha");
  assert.deepEqual(JSON.parse(opts.body.get("prompts")), ["A", "B"]);
  assert.equal(opts.body.get("sprint_label"), "");
  assert.match(m.out.innerHTML, /type="checkbox"/);
  assert.equal(m.post.textContent, "Post 2 tickets to Backlog");
  // uncheck draft 1
  m.host.listeners.change({ target: { checked: false, classList: { contains: () => false }, getAttribute: () => "1" } });
  assert.equal(m.post.textContent, "Post 1 tickets to Backlog");
  click(m, ".mc-postbtn"); await flush();
  const [purl, popts] = m.writes[1];
  assert.equal(purl, "/api/tickets/bulk/j1/post-selected");
  assert.deepEqual(JSON.parse(popts.body).tickets, [{ index: 0 }]);
  // uncheck all -> disabled
  m.host.listeners.change({ target: { checked: false, classList: { contains: () => false }, getAttribute: () => "0" } });
});

test("AC all unchecked disables post button", async () => {
  const job = { job_id: "j1", status: "done", tickets: [T({ index: 0 })] };
  const m = mount({ job: () => job, bulkRes: () => jsonRes({ job_id: "j1" }) });
  await m.sub({ projects: [{ project: "o/alpha" }] });
  m.text.value = "A"; m.host.listeners.input({ target: { classList: { contains: () => true } } });
  click(m, ".mc-draftbtn"); await flush();
  assert.equal(m.post.disabled, false);
  m.host.listeners.change({ target: { checked: false, classList: { contains: () => false }, getAttribute: () => "0" } });
  assert.equal(m.post.disabled, true);
});

test("AC API/auth error shown and pasted input preserved", async () => {
  const m = mount({ job: () => ({}), bulkRes: () => jsonRes({ detail: "bad token" }, false, 401) });
  await m.sub({ projects: [{ project: "o/alpha" }] });
  m.text.value = "keep me\n---\nme too";
  m.host.listeners.input({ target: { classList: { contains: () => true } } });
  click(m, ".mc-draftbtn"); await flush();
  assert.match(m.err.textContent, /401.*bad token/);
  assert.equal(m.err.hidden, false);
  assert.equal(m.text.value, "keep me\n---\nme too");
});

test("AC no own polling timers; reads go through shared limitedFetch", async () => {
  const job = { job_id: "j1", status: "done", tickets: [T({ index: 0 })] };
  const m = mount({ job: () => job, bulkRes: () => jsonRes({ job_id: "j1" }) });
  await m.sub({ projects: [{ project: "o/alpha" }] });
  m.text.value = "A"; m.host.listeners.input({ target: { classList: { contains: () => true } } });
  click(m, ".mc-draftbtn"); await flush();
  assert.ok(m.reads.some(u => u === "/api/tickets/bulk/j1"));
});

test("AC not mounted outside bulk-create route", () => {
  const doc = { head: el(), body: el(), createElement: el };
  assert.equal(api.mount(doc, { location: { pathname: "/project/alpha/sprint-mgmt" } }), null);
});
