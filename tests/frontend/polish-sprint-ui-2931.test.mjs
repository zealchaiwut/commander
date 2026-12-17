import test from "node:test";
import assert from "node:assert/strict";

const listeners = {};
const mkEl = (id, extra = {}) => ({ id, classList: { _s: new Set(), add(c){this._s.add(c)}, remove(c){this._s.delete(c)}, contains(c){return this._s.has(c)} }, focused:false, focus(){ focused = this; }, style:{setProperty(){},removeProperty(){}}, ...extra });
let focused = null;
const trigger = mkEl("stab-more-trigger", { setAttribute() {} });
const items = [mkEl("stab-deploy"), mkEl("stab-settings")];
const dropdown = mkEl("dd");
const group = mkEl("stab-group-more", {
  querySelectorAll: (s) => (s.includes("menuitem") ? items : []),
  querySelector: (s) => (s === ".stab-dropdown" ? dropdown : trigger),
});
items.forEach((i) => (i.focus = () => { focused = i; }));
trigger.focus = () => { focused = trigger; };
globalThis.document = {
  addEventListener: (t, f) => { (listeners[t] ||= []).push(f); },
  getElementById: (id) => ({ "stab-group-more": group, "stab-more-trigger": trigger }[id] || null),
  querySelector: () => null,
  querySelectorAll: (s) => (s === ".stab-group.open" && group.classList.contains("open") ? [group] : []),
  get activeElement() { return focused; },
};
globalThis.window = { addEventListener() {}, innerWidth: 1440 };
const tabs = await import("../../apps/dashboard/static/src/shell/tabs.js");
const key = (k) => { let prevented = false; listeners.keydown.forEach((f) => f({ key: k, preventDefault: () => (prevented = true) })); return prevented; };
const ev = { stopPropagation() {} };

test("AC4 click toggles open; outside click closes", () => {
  tabs.toggleStabDropdown("more", ev);
  assert.ok(group.classList.contains("open"));
  listeners.click.forEach((f) => f({}));
  assert.ok(!group.classList.contains("open"));
});
test("AC4 Esc closes and returns focus to trigger", () => {
  tabs.toggleStabDropdown("more", ev);
  items[0].focus();
  key("Escape");
  assert.ok(!group.classList.contains("open"));
  assert.equal(focused, trigger);
});
test("AC4 arrow keys move between items and wrap", () => {
  tabs.toggleStabDropdown("more", ev);
  items[0].focus();
  key("ArrowDown"); assert.equal(focused, items[1]);
  key("ArrowDown"); assert.equal(focused, items[0]);
  key("ArrowUp"); assert.equal(focused, items[1]);
});
test("AC1 new-sprint drop zone copy", async () => {
  const { planNewSprintTargetHtml } = await import("../../apps/dashboard/static/src/sprint-board/plan-backlog.js");
  const text = planNewSprintTargetHtml().replace(/<[^>]+>/g, "");
  assert.equal(text, "+ New sprint — drop a ticket here");
});
test("AC5 overview manage link is quiet text link to deploy", async () => {
  const { tableHtml } = await import("../../apps/dashboard/static/src/overview/environments.js");
  const html = tableHtml([{ project: "p", env: "prd", branch: "main", git_sha: "abc", port: 1, host: "l", commits_behind: 0 }], {});
  const m = html.match(/<a [^>]*overview\.environments\.manage[^>]*>([^<]*)<\/a>/);
  assert.ok(m, "link present");
  assert.equal(m[1], "Manage in More › Deploy");
  assert.match(m[0], /href="\/project\/p\/deploy"/);
  assert.match(m[0], /background:none/);
  assert.match(m[0], /border:0/);
  assert.match(m[0], /underline/);
  assert.ok(!/<button/.test(m[0]));
});
