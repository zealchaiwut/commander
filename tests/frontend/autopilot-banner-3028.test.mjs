/** Issue #3028 AC tests: sidebar entry, banner, header, inline repairs. No live HTTP. */
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import * as B from "../../apps/dashboard/static/src/run/autopilot-banner.js";
import { runHeaderHtml, startedByLabel } from "../../apps/dashboard/static/src/run/run-header.js";

const require = createRequire(import.meta.url);
const SB = require("../../apps/dashboard/static/shell-sidebar.js");

const base = { projects: [{ name: "A", repo: "o/a", slug: "a" }], attention_count: 0 };
const sidebar = (ap, extra = {}) => SB.renderSidebar({ ...base, autopilot: ap, ...extra }, "/");

test("sidebar: hidden when never run", () => {
  assert.ok(!sidebar({ ever_run: false, active: false }).includes("ap.sidebar"));
});
test("sidebar: idle entry has no chip", () => {
  const h = sidebar({ ever_run: true, active: false });
  assert.ok(h.includes('data-ref="ap.sidebar"') && h.includes("Autopilot") && h.includes("<svg"));
  assert.ok(!h.includes("ap.sidebar.chip"));
});
test("sidebar: entry above Projects with 'until HH:MM' chip", () => {
  const iso = new Date(2026, 11, 23, 6, 5).toISOString();
  const h = sidebar({ ever_run: true, active: true, stop_at: iso });
  assert.ok(h.includes("until 06:05"));
  assert.ok(h.indexOf("ap.sidebar") < h.indexOf(">PROJECTS<"));
});
test("sidebar: project AP x/y pill", () => {
  const h = SB.renderSidebar({ ...base, projects: [{ ...base.projects[0], autopilot: { position: { x: 2, y: 3 } } }] }, "/");
  assert.ok(h.includes("AP 2/3"));
});

test("banner content and actions", () => {
  const h = B.bannerHtml({ autopilot_id: "ap1", status: "running", position: { x: 2, y: 3 },
    last_merge: { sprint: "sprint-7", at: new Date(2026, 11, 23, 1, 0).toISOString() },
    stop_at: new Date(2026, 11, 23, 6, 0).toISOString(), repairs: 1 }, "a");
  for (const s of ["sprint 2 of 3", "Sprint 7 merged", "01:00", "06:00", "1 repair so far", "Open night", "Pause", "Stop"])
    assert.ok(h.includes(s), s);
});
test("banner stopping state", () => {
  const h = B.bannerHtml({ autopilot_id: "ap1", status: "stopping", position: { x: 1, y: 1 }, repairs: 0 });
  assert.ok(h.includes("stopping after current step"));
  assert.ok(B.bannerHtml(null) === "");
});
test("Stop asks confirmation, posts only when confirmed", async () => {
  const urls = [];
  const f = async (u, o) => { urls.push([u, o.method]); return { ok: true, json: async () => ({}) }; };
  let asked = "";
  assert.equal(await B.apBannerAction("stop", "ap1", f, (m) => { asked = m; return false; }), false);
  assert.equal(urls.length, 0);
  assert.match(asked, /finish the current step, then stop/i);
  await B.apBannerAction("stop", "ap1", f, () => true);
  assert.deepEqual(urls[0], ["/api/autopilot/ap1/stop", "POST"]);
});

test("run header says started by Autopilot HH:MM", () => {
  assert.equal(startedByLabel({ started_by: "autopilot" }), "Started by Autopilot");
  const h = runHeaderHtml({ status: "running", sprint_label: "sprint-9", started_by: "autopilot",
    started_at: "2026-12-22T18:30:00Z", ticket_statuses: [] }); // 01:30 Asia/Bangkok, in any runner timezone
  assert.match(h, /Started by Autopilot 01:30/);
});

test("inline repairs: icon, text, proof, undo only for undoable; sprint-level separate", () => {
  const acts = [
    { id: "1", kind: "quarantine", sprint: "s1", ticket: 5, undoable: true, evidence_links: ["http://x/p"] },
    { id: "2", kind: "revert", sprint: "s1", ticket: null, undoable: false },
    { id: "3", kind: "park", sprint: "s2", ticket: 5 },
  ];
  const t = B.repairsFor(acts, { project: undefined, sprint: "s1", ticket: 5 });
  assert.deepEqual(t.map((a) => a.id), ["1"]);
  const h = B.repairsHtml(t);
  assert.ok(h.includes("<svg") && h.includes("ap.inline-repair.proof") && h.includes("ap.inline-repair.undo"));
  assert.ok(!B.repairRowHtml(acts[1]).includes("undo\""));
  assert.deepEqual(B.repairsFor(acts, { project: undefined, sprint: "s1" }).map((a) => a.id), ["2"]);
});
test("undo posts to repairs endpoint", async () => {
  const urls = [];
  await B.apUndo("9", async (u, o) => { urls.push([u, o.method]); return { ok: true }; });
  assert.deepEqual(urls[0], ["/api/repairs/9/undo", "POST"]);
});
test("no own polling: update reuses status snapshot and fetches repairs only on change", async () => {
  const urls = [];
  const f = async (u) => { urls.push(u); return { ok: true, json: async () => ({ actions: [] }) }; };
  const st = { projects: [{ name: "a", autopilot: { autopilot_id: "z1", repairs: 1, position: { x: 1, y: 1 } } }] };
  B.apBannerUpdate(st, f); B.apBannerUpdate(st, f);
  await new Promise((r) => setTimeout(r, 5));
  assert.equal(urls.length, 1);
  B.apBannerUpdate({ projects: [{ name: "a", autopilot: { ...st.projects[0].autopilot, repairs: 2 } }] }, f);
  await new Promise((r) => setTimeout(r, 5));
  assert.equal(urls.length, 2);
});
