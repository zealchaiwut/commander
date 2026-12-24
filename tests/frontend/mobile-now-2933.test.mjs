// Behavioural tests for issue #2933 (mobile Now screen).
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const api = require(new URL("../../apps/dashboard/static/mobile-now.js", import.meta.url).pathname);

const status = { projects: [
  { project: "o/alpha-app", running: { label: "sprint-7", done: 2, failed: 1, running: 1, queued: 1, total: 5, current_issue: 12, current_step: "coder" } },
  { project: "o/beta", running: null }, { project: "o/gamma", running: null }] };
const act = (type) => ({ type, label: type, method: "POST", url: "/x/" + type });
const rows = [
  { id: "1", type: "failed", ticket: 5, title: "T", project: "alpha", actions: [{ type: "open_log", href: "/l" }, act("retry")] },
  { id: "2", type: "merge", sprint: "sprint-7", project: "alpha", actions: [{ type: "finish", href: "/f" }] },
  { id: "3", type: "not_ready", sprint: "sprint-8", project: "beta", actions: [{ type: "fix_readiness", href: "/r" }] },
  { id: "4", type: "uat", sprint: "sprint-9", project: "beta", actions: [act("sign_off")] },
  { id: "5", type: "something_else", sprint: "s", actions: [] }];

function fakeHost() {
  const secs = {};
  return { secs, querySelector(sel) { const k = /"([^"]+)"/.exec(sel)[1]; return secs[k] ||= { innerHTML: "" }; } };
}

test("AC2/7 grouping splits running vs idle projects", () => {
  const g = api.groupStatus(status);
  assert.deepEqual(g.running.map(r => r.repo), ["o/alpha-app"]);
  assert.deepEqual(g.idle.map(r => r.repo), ["o/beta", "o/gamma"]);
  assert.deepEqual(api.groupStatus(null), { running: [], idle: [] });
});

test("AC3/9 action mapping Failed->Retry, Merge->Finish, Not ready->Fix, UAT->Sign off (#3087); others dropped", () => {
  const n = api.needsYou(rows);
  assert.deepEqual(n.map(x => [x.type, x.label]), [["failed", "Retry"], ["merge", "Finish"], ["not_ready", "Fix"], ["uat", "Sign off"]]);
  assert.equal(n[0].action.type, "retry");
  assert.equal(n[1].action.type, "finish");
  assert.equal(n[2].action.type, "fix_readiness");
  assert.equal(n[3].action.type, "sign_off");
});

test("AC2/3/4 render: one card per running sprint, exactly one button per needs-you row, idle list", () => {
  const h = fakeHost();
  api.render(h, status, { rows });
  const s = h.secs;
  assert.equal((s["m.running"].innerHTML.match(/mn-run"/g) || []).length, 1);
  assert.match(s["m.running"].innerHTML, /2\/5/);
  const needs = s["m.needs-you"].innerHTML.split('class="mn-need"').slice(1);
  assert.equal(needs.length, 4);
  needs.forEach(x => assert.equal((x.match(/<button/g) || []).length, 1));
  assert.match(s["m.needs-you"].innerHTML, />Retry</);
  assert.match(s["m.needs-you"].innerHTML, />Finish</);
  assert.match(s["m.needs-you"].innerHTML, />Fix</);
  assert.match(s["m.needs-you"].innerHTML, />Sign off</);
  assert.match(s["m.idle-projects"].innerHTML, /Beta/);
  assert.match(s["m.idle-projects"].innerHTML, /Gamma/);
  assert.doesNotMatch(s["m.idle-projects"].innerHTML, /Alpha/);
});

test("AC2 empty states", () => {
  const h = fakeHost();
  api.render(h, { projects: [] }, { rows: [] });
  assert.match(h.secs["m.running"].innerHTML, /Nothing running/);
});

test("AC5/7 tappable targets have 44px min size and no horizontal overflow rules", () => {
  assert.match(api.CSS, /\.mn-btn\{[^}]*min-height:44px/);
  assert.match(api.CSS, /\.mn-card\{[^}]*min-height:44px/);
  assert.match(api.CSS, /max-width:100vw/);
});

test("AC8 desktop hidden: container display:none outside the mobile media query", () => {
  assert.ok(api.CSS.startsWith(".mn-root{display:none}@media (max-width:767px)"));
});
