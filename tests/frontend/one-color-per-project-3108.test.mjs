import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { rowHtml as attRow, lineText } from "../../apps/dashboard/static/src/overview/needs-attention.js";
import { rowHtml as projRow, COLUMNS } from "../../apps/dashboard/static/src/overview/projects-table.js";
import { tableHtml as envTable } from "../../apps/dashboard/static/src/overview/environments.js";
import { contrast, readableText } from "../../apps/dashboard/static/src/shared/project-color.js";

const require = createRequire(import.meta.url);
const { renderSidebar } = require("../../apps/dashboard/static/shell-sidebar.js");
const COLORS = ["#3B82F6", "#8B5CF6", "#0D9488", "#F97316"];

test("AC3/4 sidebar square is the project colour whatever the status", () => {
  for (const status of ["running", "idle", "uat-pending"]) {
    const h = renderSidebar({ projects: COLORS.map((c, i) => ({ name: "P" + i, slug: "p" + i, repo: "o/p" + i, color: c, status,
      sprint_running: status === "running" ? { label: "sprint-1", progress: { done: 1, total: 2 } } : null })) }, "/");
    for (const c of COLORS) assert.ok(h.includes('data-color="' + c + '" style="background:' + c + '"'), status + c);
    assert.doesNotMatch(h, /ss-dot-(running|idle|uat-pending)/);
  }
});

test("AC3 tag, projects table and environments use the same colour", () => {
  const row = { kind: "uat_waiting", id: "x", project: "Lookout", color: "#0D9488", sprint: "sprint-1065", reason: "10 tickets waiting for sign-off",
    created_at: new Date(Date.now() - 4 * 3600e3).toISOString(), actions: [] };
  assert.match(attRow(row, Date.now()), /data-ref="ov.attention.project-tag" data-color="#0D9488" style="background:#0D9488/);
  assert.match(projRow({ repo: "o/lookout", name: "Lookout", color: "#0D9488", status: "idle" }), /ov-sq" data-ref="ov.project-color" data-color="#0D9488"/);
  assert.match(envTable([{ project: "lookout", env: "uat", repo: "o/lookout", commits_behind: 0 }], {}, [{ project: "lookout", name: "Lookout", repo: "o/lookout", color: "#0D9488" }]), /ov-sq" data-ref="ov.project-color" data-color="#0D9488"/);
});

test("AC5 attention line is 'Sprint N · reason · age' after chip and tag", () => {
  const now = Date.now();
  const row = { kind: "uat_waiting", id: "x", project: "Lookout", color: "#0D9488", sprint: "sprint-1065", reason: "10 tickets waiting for sign-off",
    created_at: new Date(now - 4 * 3600e3).toISOString(), actions: [] };
  assert.equal(lineText(row, now), "Sprint 1065 · 10 tickets waiting for sign-off · 4h ago");
  const h = attRow(row, now);
  assert.ok(h.indexOf("ov-pill") < h.indexOf("ov-tag") && h.indexOf("ov-tag") < h.indexOf("ov-what"));
});

test("AC6 Started by column removed", () => {
  assert.ok(!COLUMNS.includes("Started by"));
  assert.doesNotMatch(projRow({ repo: "o/a", name: "a", status: "idle", started_by: "me" }), /started-by/);
});

test("AC7 tag text has >= 4.5:1 contrast on every palette colour", () => {
  const all = [...COLORS, "#EC4899", "#CA8A04", "#0891B2", "#DC2626", "#4D7C0F", "#6366F1", "#6B7280"];
  for (const c of all) assert.ok(contrast(c, readableText(c)) >= 4.5, c);
  assert.match(attRow({ kind: "uat_waiting", id: "x", project: "L", color: "#F97316", sprint: "sprint-1", actions: [] }, Date.now()), /color:#111111/);
});
