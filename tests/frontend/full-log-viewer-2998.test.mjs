import test from "node:test";
import assert from "node:assert/strict";
import * as lv from "../../apps/dashboard/static/src/run/log-viewer.js";
import * as fd from "../../apps/dashboard/static/src/sprint-board/failure-drawer.js";
import { logTailShellHtml } from "../../apps/dashboard/static/src/run/run-log-events.js";

function mkDoc() {
  const els = {};
  const mk = (id) => ({ id, innerHTML: "", textContent: "", querySelector: () => null });
  const listeners = {};
  return { els, listeners,
    getElementById: (id) => els[id] || null,
    createElement: () => mk(""),
    body: { appendChild(e) { els[e.id] = e; } },
    querySelector: () => null,
    addEventListener(t, f) { (listeners[t] ||= []).push(f); } };
}
const target = (sel, dataset) => ({ closest: (s) => (s.includes(sel) ? { dataset } : null) });
const okFetch = (urls) => async (u) => { urls.push(u); return { ok: true, status: 200, text: async () => "line1\nline2" }; };

test("AC1 Full log click opens viewer scoped to ticket+step, with toggle/follow/copy", async () => {
  const doc = mkDoc(), urls = [];
  const e = { target: target("[data-lv-open]", { lvOpen: "42", lvRun: "r1", lvStep: "tester" }), preventDefault() {} };
  assert.equal(lv.handleViewerClick(e, doc, okFetch(urls)), true);
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(lv.lvState.open, true);
  assert.equal(lv.lvState.issue, "42");
  assert.equal(lv.lvState.step, "tester");
  assert.equal(lv.lvState.follow, true);
  assert.ok(urls[0].includes("/api/sprints/dispatch/r1/log") && urls[0].includes("issue=42") && urls[0].includes("step=tester"));
  const html = doc.els["lv-root"].innerHTML;
  assert.match(html, /inset:0/);
  assert.match(html, /lv-follow/); assert.match(html, /lv-copy/); assert.match(html, /lv-toggle/);
  assert.match(html, /#42/);
  assert.equal(lv.lvState.text, "line1\nline2");
  // copy
  let copied; await lv.copyLog({ clipboard: { writeText: async (t) => { copied = t; } } });
  assert.equal(copied, "line1\nline2");
  lv.closeLogViewer();
  assert.equal(lv.lvState.open, false);
});

test("AC1 Run page Full log link carries viewer attrs", () => {
  const h = logTailShellHtml({ issue: 7, agent: "coder", runId: "rr", sprint: "s", project: "o/r" });
  assert.match(h, /data-lv-open="7"/); assert.match(h, /data-lv-run="rr"/); assert.match(h, /data-lv-step="coder"/);
});

test("AC2 failure drawer opens only for failed tickets, never from Full log", async () => {
  assert.equal(fd.isFailedStatus("passed"), false);
  assert.equal(fd.isFailedStatus("running"), false);
  assert.equal(fd.isFailedStatus("failed"), true);
  const click = async (status) => {
    const doc = mkDoc(), calls = [];
    const f = async (u) => { calls.push(u); return { ok: true, status: 200, json: async () => ({}), text: async () => "" }; };
    fd.failureDrawerInit(doc, f);
    const ds = { fdLog: "9", fdSprint: "sprint-1", fdProject: "o/r", fdTitle: "t", fdReason: "", fdStatus: status };
    const ev = { target: target("[data-fd-log]", ds), preventDefault() {} };
    for (const h of doc.listeners.click || []) await h(ev);
    await new Promise((r) => setTimeout(r, 10));
    return { doc, calls };
  };
  const passed = await click("passed");
  assert.equal(passed.calls.length, 0);
  assert.ok(!passed.doc.els["fd-root"] || !passed.doc.els["fd-root"].innerHTML);
  const failed = await click("failed");
  assert.ok(failed.calls.length > 0 || (failed.doc.els["fd-root"] && failed.doc.els["fd-root"].innerHTML));
  // Full log opener never touches failure drawer
  const doc = mkDoc();
  lv.handleViewerClick({ target: target("[data-lv-open]", { lvOpen: "1", lvRun: "r", lvStep: "coder" }), preventDefault() {} }, doc, okFetch([]));
  assert.ok(!doc.els["fd-root"]);
  lv.closeLogViewer();
});

test("AC3 follow-tail pins on, stops when user scrolls up, resumes at bottom", () => {
  const up = { scrollHeight: 1000, scrollTop: 100, clientHeight: 300 };
  const bottom = { scrollHeight: 1000, scrollTop: 700, clientHeight: 300 };
  assert.equal(lv.followAfterScroll(up), false);
  assert.equal(lv.followAfterScroll(bottom), true);
  // paint pins to bottom while follow on
  const doc = mkDoc(), body = { scrollTop: 0, scrollHeight: 555, textContent: "" };
  doc.querySelector = () => body;
  lv.openLogViewer({ runId: "r", issue: 1, step: "coder" }, doc, okFetch([]));
  return new Promise((r) => setTimeout(r, 10)).then(() => {
    assert.equal(body.scrollTop, 555);
    lv.lvState.follow = false; body.scrollTop = 3;
    lv.lvFetch().then(() => {});
    lv.closeLogViewer();
  });
});
