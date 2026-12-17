// Behavioural tests for issue #2935 (mobile Retry bottom sheet).
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const api = require(new URL("../../apps/dashboard/static/mobile-retry-sheet.js", import.meta.url).pathname);

const ctx = { issue: 12, sprint: "sprint-1043", runId: "r1", repo: "o/r", row: { title: "T", reason: "tester · boom" } };

// Minimal fake DOM: enough for open()/close()/submit flows.
function fake({ mobile = true, fetchImpl } = {}) {
  const els = {};
  const mk = (o = {}) => Object.assign({ disabled: false, hidden: true, textContent: "", value: "", checked: false, focused: 0,
    focus() { this.focused++; doc.activeElement = this; }, classList: { toggle() {} } }, o);
  const opener = mk({ id: "opener" });
  const mode = mk({ value: "tester", checked: true });
  const note = mk();
  const retry = mk(), backlog = mk(), err = mk();
  const listeners = {};
  const root = { className: "", attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, set innerHTML(h) { this.html = h; },
    addEventListener(t, f) { listeners[t] = f; }, remove() { this.removed = true; },
    querySelector(s) {
      if (s === 'input[name="mrs-mode"]:checked') return mode;
      if (s === ".mrs-note") return note; if (s === ".mrs-err") return err;
      if (s === '[data-act="retry"]') return retry; if (s === '[data-act="backlog"]') return backlog;
      return null;
    },
    querySelectorAll() { return [mode, note, retry, backlog]; } };
  const docListeners = {};
  const doc = { activeElement: opener, body: { classList: { add() { this.locked = true; }, remove() { this.locked = false; } }, style: {}, appendChild() {} },
    head: { appendChild() {} }, createElement: (t) => (t === "style" ? {} : root),
    addEventListener(t, f) { docListeners[t] = f; }, removeEventListener(t) { delete docListeners[t]; } };
  const calls = [];
  const win = { matchMedia: () => ({ matches: mobile }), commanderStatus: { dispatchRunCached: (...a) => calls.push(["refresh", ...a]) },
    fetch: fetchImpl || ((u, o) => { calls.push([u, JSON.parse(o.body)]); return Promise.resolve({ ok: true }); }) };
  Object.assign(els, { opener, mode, note, retry, backlog, err, root, doc, docListeners, listeners, calls });
  return { win, doc, ...els };
}

test("AC label: Retry in Sprint N.k computed from sprint label", () => {
  assert.equal(api.childLabel("sprint-1043"), "1043.1");
  assert.equal(api.childLabel("sprint-1043.2"), "1043.3");
  const html = api.sheetHtml(ctx, { mode: "tester" });
  assert.match(html, /Retry in Sprint 1043\.1/);
});

test("AC default mode tester selected, one radio group", () => {
  const html = api.sheetHtml(ctx, { mode: "tester" });
  assert.match(html, /value="tester" checked/);
  assert.doesNotMatch(html, /value="whole" checked/);
  assert.equal((html.match(/name="mrs-mode"/g) || []).length, 2);
  assert.match(html, /Tester step only/); assert.match(html, /Whole ticket/);
});

test("AC dialog a11y, why block, edit spec link", () => {
  const html = api.sheetHtml(ctx, { mode: "tester" });
  assert.match(html, /role="dialog" aria-modal="true" aria-label="[^"]+"/);
  assert.match(html, /data-ref="m.retry-why"[\s\S]*tester · boom/);
  assert.match(html, /href="https:\/\/github.com\/o\/r\/issues\/12" target="_blank" rel="noopener"/);
  assert.match(html, /<textarea/);
});

test("AC retry payload: mode + note, empty note omitted", () => {
  assert.deepEqual(api.buildBody("o/r", 12, "whole", " hi "), { project: "o/r", tickets: [12], mode: "ticket", note: "hi" });
  assert.deepEqual(api.buildBody("o/r", 12, "tester", ""), { project: "o/r", tickets: [12], mode: "step" });
});

test("AC focus trap wraps in both directions", () => {
  const a = {}, b = {}, c = {};
  assert.equal(api.trapTarget([a, b, c], c, false), a);
  assert.equal(api.trapTarget([a, b, c], a, true), c);
  assert.equal(api.trapTarget([a, b, c], b, false), null);
  assert.equal(api.trapTarget([a, b, c], {}, false), a);
});

test("AC open: focus inside, scroll locked; Esc closes and restores focus", () => {
  const f = fake(); const s = api.create(f.win, f.doc);
  assert.ok(s.open(ctx));
  assert.equal(f.mode.focused, 1); assert.equal(f.doc.body.style.overflow, "hidden"); assert.ok(f.doc.body.classList.locked);
  f.docListeners.keydown({ key: "Escape", preventDefault() {} });
  assert.ok(f.root.removed); assert.equal(f.opener.focused, 1); assert.equal(f.doc.body.classList.locked, false);
});

test("AC close button and scrim close", () => {
  for (const t of [{ getAttribute: (k) => (k === "data-act" ? "close" : null) }, { getAttribute: (k) => (k === "data-ref" ? "m.retry-scrim" : null) }]) {
    const f = fake(); const s = api.create(f.win, f.doc); s.open(ctx);
    f.listeners.click({ target: { closest: () => t } });
    assert.ok(f.root.removed); assert.equal(f.opener.focused, 1);
  }
});

test("AC submit sends one request with mode+note, closes, refreshes via shared poller", async () => {
  const f = fake(); const s = api.create(f.win, f.doc); s.open(ctx);
  f.mode.value = "whole"; f.note.value = "careful";
  const p1 = s.submitRetry(); const p2 = s.submitRetry(); // double tap
  assert.equal(f.retry.disabled, true);
  assert.equal(await p2, false); assert.equal(await p1, true);
  const posts = f.calls.filter(c => c[0] !== "refresh");
  assert.equal(posts.length, 1);
  assert.equal(posts[0][0], "/api/sprints/sprint-1043/retry-child");
  assert.deepEqual(posts[0][1], { project: "o/r", tickets: [12], mode: "ticket", note: "careful" });
  assert.deepEqual(f.calls.find(c => c[0] === "refresh"), ["refresh", "r1", { force: true }]);
  assert.ok(f.root.removed);
});

test("AC failure keeps sheet open with inline error, mode and note kept", async () => {
  const f = fake({ fetchImpl: () => Promise.resolve({ ok: false, status: 400, json: () => Promise.resolve({ detail: "not retryable" }) }) });
  const s = api.create(f.win, f.doc); s.open(ctx);
  f.mode.value = "whole"; f.note.value = "keep me";
  assert.equal(await s.submitRetry(), false);
  assert.ok(!f.root.removed); assert.match(f.err.textContent, /not retryable/); assert.equal(f.err.hidden, false);
  assert.equal(s.state().mode, "whole"); assert.equal(s.state().note, "keep me"); assert.equal(f.retry.disabled, false);
});

test("AC move to backlog uses existing sprint-label endpoint then closes", async () => {
  const f = fake(); const s = api.create(f.win, f.doc); s.open(ctx);
  assert.equal(await s.submitBacklog(), true);
  assert.deepEqual(f.calls[0], ["/api/issues/12/sprint-label", { sprint_label: "backlog", project: "o/r" }]);
  assert.ok(f.root.removed);
});

test("AC desktop: sheet not rendered", () => {
  const f = fake({ mobile: false }); const s = api.create(f.win, f.doc);
  assert.equal(s.open(ctx), null); assert.ok(!f.root.html);
});
