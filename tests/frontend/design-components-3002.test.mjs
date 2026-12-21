import test from "node:test";
import assert from "node:assert/strict";
import { Button, Chip, Switch, Segmented, Card, EmptyState, Field, CHIP_STATES }
  from "../../apps/dashboard/static/src/design/components.js";
import { renderDesignPage } from "../../apps/dashboard/static/src/design/page.js";
import { fmtDate } from "../../apps/dashboard/static/src/run/run-dates.js";

const NOW = Date.parse("2025-12-22T00:00:00Z");

test("Button variants", () => {
  assert.match(Button({ label: "Go", variant: "primary" }), /ds-btn--primary[^>]*>Go</);
  assert.match(Button({ label: "L", variant: "link" }), /ds-btn--link/);
  assert.match(Button({ label: "x", variant: "bogus" }), /ds-btn--secondary/);
  assert.match(Button({ label: "x", disabled: true }), /disabled/);
});
test("Chip five states, sentence case", () => {
  assert.equal(CHIP_STATES.length, 5);
  for (const s of CHIP_STATES) assert.match(Chip({ state: s }), new RegExp(`ds-chip--${s}`));
  assert.match(Chip({ state: "running", label: "RUNNING NOW" }), />Running now</);
  assert.match(Chip({ state: "zzz" }), /ds-chip--idle/);
});
test("Switch", () => {
  assert.match(Switch({ label: "A", checked: true }), /role="switch" checked/);
  assert.doesNotMatch(Switch({ label: "A" }), /checked/);
});
test("Segmented", () => {
  const h = Segmented({ options: ["a", "b"], value: "b" });
  assert.equal((h.match(/ds-seg__item/g) || []).length, 2);
  assert.equal((h.match(/is-active/g) || []).length, 1);
});
test("Card uses shared date formatter", () => {
  const ts = NOW - 5 * 60000;
  assert.match(Card({ title: "SPRINT Summary", timestamp: ts, now: NOW }), /<h3>Sprint summary<\/h3>.*5 min ago/s);
  const old = "2025-12-21T05:49:00+07:00";
  assert.match(Card({ title: "t", timestamp: old, now: NOW }), />21 Dec 05:49</);
  assert.equal(fmtDate(old, NOW), "21 Dec 05:49");
  assert.equal(fmtDate(NOW - 3 * 3600000, NOW), "3 h ago");
  assert.equal(fmtDate("2025-12-21T00:00:00Z", NOW + 0), "21 Dec 07:00");
});
test("EmptyState and Field", () => {
  assert.match(EmptyState({ title: "NO RUNS", hint: "h" }), /<h3>No runs<\/h3><p>h<\/p>/);
  assert.match(Field({ label: "Name", value: "<x>" }), /for="name".*value="&lt;x&gt;"/s);
  assert.match(Field({ label: "E", error: "bad" }), /has-error.*bad/s);
});
test("design page shows every component and state", () => {
  const h = renderDesignPage(NOW);
  for (const s of CHIP_STATES) assert.match(h, new RegExp(`ds-chip--${s}`));
  for (const c of ["ds-btn--primary", "ds-btn--link", "ds-switch", "ds-seg", "ds-card", "ds-empty", "ds-field"])
    assert.ok(h.includes(c), c);
});
