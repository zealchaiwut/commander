import test from "node:test";
import assert from "node:assert/strict";
import * as fd from "../../apps/dashboard/static/src/sprint-board/failure-drawer.js";

function fakeDoc() {
  const root = { id: "fd-root", innerHTML: "", querySelector: () => null };
  const listeners = {};
  return {
    root, listeners,
    getElementById: () => root,
    createElement: () => root,
    body: { appendChild() {} },
    addEventListener(t, f) { (listeners[t] ||= []).push(f); },
  };
}
const resp = (status, json) => ({ ok: status < 400, status, json: async () => json });

test("drawer html: refs, modes, actions, default mode, empty states", () => {
  const h = fd.drawerHtml({ issue: 5, sprint: "sprint-7", mode: "tester" });
  for (const r of ["history.failure-drawer", "history.retry-mode", "history.retry-actions"])
    assert.ok(h.includes(`data-ref="${r}"`));
  assert.ok(h.includes("Tester step only") && h.includes("Whole ticket"));
  assert.ok(h.includes("Retry in Sprint 7.1"));
  assert.ok(h.includes("Edit spec &amp; retry") && h.includes("Move to backlog"));
  assert.match(h, /value="tester" checked/);
  assert.ok(!/value="whole" checked/.test(h));
  // #3000: the three stacked empty lines collapse into one empty state.
  assert.ok(h.includes("No run record was kept") && !h.includes("No failure reason recorded") && !h.includes("No log excerpt"));
});

test("retry label for child sprint and body shape", () => {
  assert.equal(fd.retryTargetLabel("sprint-7.2"), "sprint-7.3");
  assert.deepEqual(fd.buildRetryBody("o/r", 5, "tester", "  "), { project: "o/r", tickets: [5], mode: "step" });
  assert.equal(fd.buildRetryBody("o/r", 5, "whole", " hi ").note, "hi");
  assert.equal(fd.buildRetryBody("o/r", 5, "whole", "").mode, "ticket");
});

test("open, Escape close, retry success + error keeps drawer", async () => {
  const calls = [];
  let retryResp = resp(200, { child_label: "sprint-7.1" });
  const f = async (url, opts) => {
    calls.push([url, opts && opts.method]);
    if (url.includes("/runs")) return resp(200, []);
    if (url.includes("/log")) return resp(200, { found: true, tail: "boom line" });
    if (url.includes("retry-child")) return retryResp;
    return resp(404, {});
  };
  const doc = fakeDoc();
  fd.failureDrawerInit(doc, f);
  await fd.openFailureDrawer({ issue: 5, sprint: "sprint-7", project: "o/r", title: "T", reason: "why" }, f, doc);
  assert.ok(doc.root.innerHTML.includes("history.failure-drawer"));
  assert.ok(doc.root.innerHTML.includes("boom line") && doc.root.innerHTML.includes("why"));

  retryResp = resp(500, { detail: "server exploded" });
  assert.equal(await fd.submitRetry(), false);
  assert.ok(doc.root.innerHTML.includes("history.failure-drawer"));
  assert.ok(doc.root.innerHTML.includes("server exploded"));
  assert.ok(!doc.root.innerHTML.includes(" disabled"));

  retryResp = resp(200, { child_label: "sprint-7.1" });
  assert.equal(await fd.submitRetry(), true);
  assert.ok(doc.root.innerHTML.includes("Queued #5"));
  const post = calls.filter((c) => c[0].includes("retry-child"));
  assert.equal(post[0][0], "/api/sprints/sprint-7/retry-child");
  assert.equal(post[0][1], "POST");

  doc.listeners.keydown[0]({ key: "Escape", target: {} });
  assert.equal(doc.root.innerHTML, "");
});

test("move to backlog posts and closes drawer", async () => {
  const calls = [];
  const f = async (url, opts) => { calls.push([url, opts && opts.body]); return resp(200, url.includes("/runs") ? [] : { ok: true, found: false }); };
  const doc = fakeDoc();
  await fd.openFailureDrawer({ issue: 9, sprint: "sprint-7", project: "o/r" }, f, doc);
  await fd.submitMoveToBacklog();
  const c = calls.find((x) => x[0] === "/api/issues/9/sprint-label");
  assert.ok(c); assert.equal(JSON.parse(c[1]).sprint_label, "backlog");
  assert.equal(doc.root.innerHTML, "");
});
