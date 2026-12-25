import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { rowHtml } from "../../apps/dashboard/static/src/overview/projects-table.js";
import { loadEnvironments } from "../../apps/dashboard/static/src/overview/environments.js";

const require = createRequire(import.meta.url);
const { renderSidebar } = require("../../apps/dashboard/static/shell-sidebar.js");

const base = { repo: "o/a", slug: "a", name: "Alpha", color: "blue" };

test("ac1 idle fixture renders Last sprint done with a dash, no bar (superseded by #3060)", () => {
  const h = rowHtml({ ...base, status: "idle", sprint: null, counts: { total: 0 },
    last_sprint: { label: "sprint-132", status: "done", counts: { total: 5, done: 5, failed: 0, running: 0 } },
    last_run: null, last_run_duration_sec: 4200 });
  assert.match(h, /Last sprint done/);
  assert.ok(!h.includes("seg-done") && !h.includes("seg-failed") && !h.includes("ovt-bar"));
  assert.match(h, /progress-empty">—</);
});

test("ac2 running fixture segment widths and legend", () => {
  const h = rowHtml({ ...base, status: "running", sprint: "sprint-9", counts: { total: 10, done: 5, failed: 2, running: 1 } });
  assert.match(h, /seg-done" style="width:50%/);
  assert.match(h, /seg-failed" style="width:20%/);
  assert.match(h, /seg-running" style="width:10%/);
  assert.match(h, /5 done, 2 failed, 1 running, 2 queued/);
});

test("ac3 uat pending fixture links to the sprint", () => {
  const h = rowHtml({ ...base, status: "uat-pending", sprint: null, uat_sprint: "sprint-166", counts: { total: 0 } });
  assert.match(h, /<a [^>]*sprint-link[^>]*href="\/project\/a\/sprint-mgmt\?sprint=166"/);
});

test("ac4 sidebar dot class and aria-label from status", () => {
  const out = {};
  for (const st of ["running", "uat-pending", "idle"]) {
    out[st] = renderSidebar({ attention_count: 0, projects: [{ ...base, status: st,
      sprint_running: st === "running" ? { label: "sprint-1031", progress: null } : null }] }, "/");
  }
  // #3108: the square is the project colour and never status; status is in the pill and row aria-label.
  const dot = (h) => h.match(/class="ss-dot"[^>]*style="background:([^"]+)"/)[1];
  assert.equal(dot(out.running), dot(out["uat-pending"]));
  assert.equal(dot(out.running), dot(out.idle));
  assert.match(out.running, /aria-label="Alpha — running"/);
  assert.match(out["uat-pending"], /ss-pill-uat-pending/);
  assert.match(out.idle, /ss-pill-idle/);
});

const card = (project, env, extra = {}) => ({ project, env, branch: "x", git_sha: "abcdef1234567", port: 1, commits_behind: 0, host: "local", ...extra });

test("ac5 no request for project not in registry", async () => {
  const host = { innerHTML: "", style: {}, setAttribute() {}, removeAttribute() {} };
  const root = { querySelector: () => host };
  const urls = [];
  await loadEnvironments(root, async (u) => {
    urls.push(u);
    if (u === "/api/deploy/overview") return { registered: ["a"], environments: [card("a", "prd"), card("a", "uat"), card("ghost", "prd"), card("ghost", "uat")] };
    return { state: "running" };
  });
  assert.ok(urls.some((u) => u.includes("/projects/a/")));
  assert.ok(!urls.some((u) => u.includes("ghost")), urls.join());
});

test("ac6 environments lists prd then uat, both visible, no expander (updated #2861)", async () => {
  const host = { innerHTML: "", style: {}, setAttribute() {}, removeAttribute() {} };
  await loadEnvironments({ querySelector: (s) => (s === '[data-ref="overview.environments"]' ? host : null) }, async (u) => {
    if (u === "/api/deploy/overview") return { registered: ["a"], environments: [card("a", "uat", { commits_behind: 45 }), card("a", "prd")] };
    return { state: "running" };
  });
  const html = host.innerHTML;
  assert.ok(!html.includes("<details"));
  assert.ok(html.indexOf('data-env="prd"') >= 0);
  assert.ok(html.indexOf('data-env="prd"') < html.indexOf('data-env="uat"'));
  assert.doesNotMatch(html, /more environment/);
});
