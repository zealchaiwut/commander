/** Issue #3071 AC4/5: Fix readiness errors + waiting + not-estimated chip tooltip. No live HTTP. */
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import * as P from "../../apps/dashboard/static/src/sprint-board/plan-not-ready.js";

const sse = (...fr) => fr.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join("");

test("done event errors parsed per ticket", () => {
  const frames = P.planParseSse(sse(["log", "Estimating #5"], ["done", { errors: ["#5 estimate: boom", "#6 estimate: failed"] }]));
  const t = P.planFixErrorsText(frames);
  assert.ok(t.includes("#5 estimate: boom") && t.includes("#6 estimate: failed"));
});
test("no errors -> empty", () => {
  assert.equal(P.planFixErrorsText(P.planParseSse(sse(["done", { errors: [] }]))), "");
});
test("waiting log detected", () => {
  const f = P.planParseSse(sse(["log", "Waiting for a free ICA slot (2 of 2 in use)"]));
  assert.equal(P.planFixWaitingText(f), "Waiting for a free ICA slot (2 of 2 in use)");
});
test("planFixReadiness surfaces done-event errors and re-fetches preflight (fetch spy)", async () => {
  const body = sse(["log", "x"], ["done", { errors: ["#5 estimate: boom"] }]);
  const urls = [];
  const fetchFn = async (u) => {
    urls.push(u);
    if (u.includes("preflight-fix")) return { ok: true, text: async () => body };
    return { ok: true, json: async () => ({ dag: { tickets: [] } }) };
  };
  const state = {};
  await P.planFixReadiness({ label: "sprint-1", repo: "o/r", state, render() {}, fetch: fetchFn });
  assert.ok(urls.some((u) => u.includes("preflight-fix")));
  assert.match(state.error, /#5 estimate: boom/);
  assert.equal(state.busy, false);
});
test("not-estimated chip carries reason tooltip and is not hidden", () => {
  const pf = { dag: { tickets: [{ id: "#5", number: 5, title: "t", estimate_status: "boom — retry queued (attempt 1 of 3 failed)" }] } };
  const html = P.planNotReadyHtml("sprint-1", { display: "S1", pf });
  assert.match(html, /data-chip="size" title="boom — retry queued \(attempt 1 of 3 failed\)">not estimated</);
  const css = fs.readFileSync(new URL("../../apps/dashboard/static/project.html", import.meta.url), "utf8");
  assert.ok(!/\.plan-chip--none\s*\{[^}]*display\s*:\s*none/.test(css));
});
test("waiting message rendered while busy", () => {
  const html = P.planNotReadyHtml("sprint-1", { display: "S1", pf: { dag: { tickets: [] } }, busy: true, waiting: "Waiting for a free ICA slot (2 of 2 in use)" });
  assert.match(html, /fix-waiting[^>]*>Waiting for a free ICA slot \(2 of 2 in use\)</);
});
