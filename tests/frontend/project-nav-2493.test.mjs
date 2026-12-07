/** Issue #2493: project header + Plan/Run/History/More routing, badge, legacy Failures redirect. */
import test from "node:test";
import assert from "node:assert/strict";

globalThis.document = { addEventListener() {}, getElementById: () => null, querySelectorAll: () => [] };
const nav = await import("../../apps/dashboard/static/src/shell/nav.js");
const { _parseUrlImpl } = await import("../../apps/dashboard/static/src/shell/url-parser.js");

test("hash/route to top-level tab mapping", () => {
  assert.equal(nav.topTabFor("sprint-mgmt", "board"), "plan");
  assert.equal(nav.topTabFor("sprint-mgmt", "running"), "run");
  assert.equal(nav.topTabFor("sprint-mgmt", "history"), "history");
  for (const t of ["tickets", "brain", "deploy", "settings"]) assert.equal(nav.topTabFor(t), "more");
  assert.equal(nav.topTabFor("global-settings"), null);
});

test("URL view param selects Run / History", () => {
  assert.equal(_parseUrlImpl("/project/x/sprint-mgmt", "?view=running").view, "running");
  assert.equal(_parseUrlImpl("/project/x/sprint-mgmt", "?view=history").view, "history");
});

test("legacy /failures path redirects to History with failed filter", () => {
  const r = _parseUrlImpl("/project/x/failures", "");
  assert.deepEqual([r.tab, r.view, r.filter], ["sprint-mgmt", "history", "failed"]);
});

test("legacy #failures hash redirects to History with failed filter", () => {
  const r = nav.resolveLegacyRoute({ slug: "x", tab: "sprint-mgmt", view: null, filter: null }, "#failures");
  assert.deepEqual([r.tab, r.view, r.filter], ["sprint-mgmt", "history", "failed"]);
  const same = { slug: "x", tab: "tickets" };
  assert.equal(nav.resolveLegacyRoute(same, "#other"), same);
});

test("failed badge count and hide-at-zero", () => {
  assert.equal(nav.failedTicketCount([{ issue_number: 1 }, { issue_number: 1 }, { issue_number: 2 }]), 2);
  assert.equal(nav.failedTicketCount([]), 0);
  assert.equal(nav.failedTicketCount(null), 0);
  assert.deepEqual(nav.failedBadgeState(0), { text: "", hidden: true });
  assert.deepEqual(nav.failedBadgeState(3), { text: "3", hidden: false });
});

test("live state differs between live and not-live", () => {
  assert.equal(nav.liveState(true), "live");
  assert.equal(nav.liveState(false), "offline");
});
