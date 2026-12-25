import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { loadAttention } from "../../apps/dashboard/static/src/overview/needs-attention.js";
import { rowHtml } from "../../apps/dashboard/static/src/overview/projects-table.js";

const require = createRequire(import.meta.url);
const { renderSidebar } = require("../../apps/dashboard/static/shell-sidebar.js");

const rows = [{ kind: "failed", repo: "o/a" }, { kind: "uat_waiting", repo: "o/a" }];
const att = { count: 2, needs_attention_count: 2, rows, last_results: [], summary: {} };

function fakeRoot() {
  const els = {};
  const mk = (k) => (els[k] = els[k] || { textContent: "", innerHTML: "", setAttribute() {}, removeAttribute() {} });
  return { els, querySelector: (s) => mk(s) };
}

test("overview count text equals the API field, not a recount", async () => {
  const root = fakeRoot();
  await loadAttention(root, async () => ({ ...att, needs_attention_count: 5, rows: [rows[0]] }));
  assert.equal(root.els['[data-ref="overview.needs-attention.count"]'].textContent, "5");
});

test("sidebar badge and overview count render the same number", async () => {
  const root = fakeRoot();
  await loadAttention(root, async () => att);
  const html = renderSidebar({ attention_count: att.needs_attention_count, projects: [] }, "/");
  assert.equal(root.els['[data-ref="overview.needs-attention.count"]'].textContent, "2");
  assert.match(html, /attention-badge">2</);
});

test("sidebar progress and overview progress render the same done/total", () => {
  const progress = { done: 2, total: 4 };
  const side = renderSidebar({ attention_count: 0, projects: [{ repo: "o/a", slug: "a", name: "Alpha",
    color: "blue", status: "running", sprint_running: { label: "sprint-9", progress } }] }, "/");
  const row = rowHtml({ repo: "o/a", slug: "a", name: "Alpha", color: "blue", status: "running",
    sprint: "sprint-9", counts: { total: 4, done: 2, failed: 0, running: 1 }, progress });
  assert.match(side, /2\/4|2 of 4|2 \/ 4/);
  assert.match(row, /2 done/);
});
