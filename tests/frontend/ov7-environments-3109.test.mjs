import test from "node:test";
import assert from "node:assert/strict";
import { tableHtml, groupsFor } from "../../apps/dashboard/static/src/overview/environments.js";

const projects = [
  { project: "commander", name: "Commander", repo: "o/commander", color: "#00f" },
  { project: "perf-coach", name: "Perf Coach", repo: "o/perf-coach", color: "#0f0" },
  { project: "brandnew", name: "Brand New", repo: "o/brandnew", color: "#888" },
];
const card = (p, env) => ({ project: p, env, branch: "develop", git_sha: "abcdef1234", port: 1, host: "local", commits_behind: 0 });

test("heading styles, not-set-up row, order and display names", () => {
  const html = tableHtml([card("perf-coach", "uat"), card("commander", "uat")], {}, projects);
  const order = [...html.matchAll(/data-ref="overview\.environments\.name"[^>]*>([^<]+)</g)].map((m) => m[1]);
  assert.deepEqual(order, ["Commander", "Perf Coach", "Brand New"]);
  assert.match(html, /font-size:17px;font-weight:700/);
  assert.match(html, /overview\.environments\.repo[^>]*font-size:13px/);
  assert.match(html, /border-top:3px solid/);
  assert.match(html, /background:var\(--surface-2\)/);
  assert.ok(html.includes("Not set up yet · Set up in More › Deploy"));
  assert.equal((html.match(/overview\.environments\.not-set-up/g) || []).length, 1);
  assert.equal((html.match(/overview\.environments\.swatch/g) || []).length, 3);
});
test("no projects list falls back to per-card groups", () => {
  assert.equal(groupsFor([card("a", "uat")], null).length, 1);
});
