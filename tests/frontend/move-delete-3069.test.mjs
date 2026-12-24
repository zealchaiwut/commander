import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import { planMenuHtml } from "../../apps/dashboard/static/src/sprint-board/plan-rows.js";

const html = fs.readFileSync(new URL("../../apps/dashboard/static/project.html", import.meta.url), "utf8");
function grab(name) {
  const i = html.indexOf(`async function ${name}(`);
  assert.ok(i > 0, name);
  let d = 0, j = html.indexOf("{", i);
  for (let k = j; k < html.length; k++) {
    if (html[k] === "{") d++;
    if (html[k] === "}" && --d === 0) return html.slice(i, k + 1);
  }
}
function run(fn, label, ctx) {
  const calls = [], confirms = [], alerts = [];
  const sandbox = {
    _smgmtRepo: () => "o/other", sprintLabelDisplay: () => "Sprint 190",
    _smgmtData: { issues: ctx.tickets }, _smgmtBoardLock() {}, _smgmtBoardUnlock() {},
    _smgmtShowToast() {}, loadSprintMgmt: async () => {},
    confirm: (m) => { confirms.push(m); return true; }, alert: (m) => alerts.push(m),
    encodeURIComponent,
    fetch: async (url, opts) => { calls.push({ url, opts }); return ctx.respond(url, opts); },
    console,
  };
  vm.createContext(sandbox);
  vm.runInContext(grab(fn), sandbox);
  return sandbox[fn](label).then(() => ({ calls, confirms, alerts }));
}
const ok = (b) => ({ ok: true, status: 200, json: async () => b, text: async () => "" });

test("AC4 delete menu item enabled for draft sprint with tickets, labelled Delete sprint", () => {
  const h = planMenuHtml("sprint-190", "Sprint 190", true, 1);
  const m = h.match(/<button[^>]*data-menu-action="delete"[^>]*>([^<]*)</);
  assert.ok(m);
  assert.equal(m[1], "Delete sprint");
  assert.ok(!/disabled/.test(m[0]));
});
test("AC5 non-draft (running) sprint delete stays disabled", () => {
  const h = planMenuHtml("sprint-190", "Sprint 190", false, 1);
  assert.match(h.match(/<button[^>]*data-menu-action="delete"[^>]*>/)[0], /disabled/);
});
test("AC4 confirm text for one ticket", async () => {
  const r = await run("smgmtDeleteSprint", "sprint-190", { tickets: [{ number: 1, sprint_label: "sprint-190" }], respond: () => ok({ unlabelled_count: 1 }) });
  assert.equal(r.confirms[0], "Delete Sprint 190? Its 1 ticket goes back to the backlog.");
  assert.match(r.calls[0].url, /project=o%2Fother/);
});
test("AC6 failures listed and label kept message", async () => {
  const r = await run("smgmtDeleteSprint", "sprint-190", { tickets: [{ number: 1, sprint_label: "sprint-190" }], respond: () => ok({ errors: ["#1 failed: boom"], label_kept: "sprint-190" }) });
  assert.match(r.alerts[0], /#1 failed: boom/);
  assert.match(r.alerts[0], /sprint-190 label is kept/);
});
test("AC2 move-to-backlog sends project on every call; failures listed", async () => {
  const r = await run("smgmtMoveSprintTicketsToBacklog", "sprint-190", {
    tickets: [{ number: 5, sprint_label: "sprint-190" }, { number: 6, sprint_label: "sprint-190" }],
    respond: (u, o) => (JSON.parse(o.body).issue === 6 ? { ok: false, status: 500, json: async () => ({}) } : ok({ ok: true })),
  });
  for (const c of r.calls) assert.equal(JSON.parse(c.opts.body).project, "o/other");
  assert.match(r.alerts[0], /#6/);
});
