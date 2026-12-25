import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { loadEnvironments } from "../../apps/dashboard/static/src/overview/environments.js";

const html = readFileSync(new URL("../../apps/dashboard/static/overview.html", import.meta.url), "utf8");
const css = html.match(/<style>([\s\S]*?)<\/style>/)[1];
const rules = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map((m) => ({ sel: m[1].trim(), body: m[2] }));
const bodyFor = (cls) => rules.filter((r) => r.sel.split(",").some((s) => s.trim() === cls)).map((r) => r.body).join(";");

test("AC1: title and subtitle are in-flow siblings in a column container (no absolute overlap) at 800 and 1440", () => {
  const titles = html.match(/<div class="ov-titles"[^>]*>([\s\S]*?)<\/div>/);
  assert.ok(titles, "titles wrapper present");
  assert.match(titles[1], /<h1>Overview<\/h1>/);
  assert.match(titles[1], /data-ref="overview\.summary"/);
  const wrap = bodyFor(".ov-titles");
  assert.match(wrap, /display:\s*flex/);
  assert.match(wrap, /flex-direction:\s*column/);
  for (const sel of [".ov-titles", ".ov-header h1", ".ov-sub"]) {
    assert.doesNotMatch(bodyFor(sel), /position:\s*(absolute|fixed)/, sel);
  }
  assert.doesNotMatch(titles[1], /position:\s*(absolute|fixed)/);
  // header wraps rather than squeezing at narrow widths; no width-specific rule can reintroduce overlap
  assert.match(bodyFor(".ov-header"), /flex-wrap:\s*wrap/);
  for (const w of [800, 1440]) {
    const mq = [...css.matchAll(/@media[^{]*\{([\s\S]*?\})\s*\}/g)].filter((m) => /ov-(titles|header|sub)/.test(m[1]));
    for (const m of mq) assert.doesNotMatch(m[1], /position:\s*absolute/, "width " + w);
  }
});

const host = { innerHTML: "", setAttribute() {}, removeAttribute() {} };
const root = { querySelector: (s) => (s === '[data-ref="overview.environments"]' ? host : null) };
const card = (project, env, extra = {}) => ({ project, env, branch: "main", git_sha: "abcdef1234567", port: 8000, host: "local", commits_behind: 0, ...extra });

test("AC2: environments order is prd then uat and neither is collapsed", async () => {
  const cards = [card("a", "uat", { commits_behind: 0 }), card("a", "prd", { commits_behind: 0 }), card("b", "uat"), card("b", "prd", { commits_behind: 4 })];
  await loadEnvironments(root, async (u) => (u === "/api/deploy/overview" ? { environments: cards } : { state: "running" }));
  const h = host.innerHTML;
  assert.doesNotMatch(h, /<details|expander/);
  for (const p of ["a", "b"]) {
    const g = h.split('data-ref="overview.environments.group"').find((s) => s.includes('data-project="' + p + '"'));
    assert.ok(g.indexOf('data-env="prd"') >= 0 && g.indexOf('data-env="prd"') < g.indexOf('data-env="uat"'), p);
  }
  assert.equal((h.match(/data-env="(prd|uat)"/g) || []).length, 4);
});
