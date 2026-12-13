// Behavioral tests for issue #2857 (Plan: one backlog panel with all tools).
import test from 'node:test';
import assert from 'node:assert/strict';
import { planBacklogPanelHtml, planBacklogRender, planBacklogInit } from '../../apps/dashboard/static/src/sprint-board/plan-backlog.js';

const tickets = [
  { number: 1, title: 'a', labels: [{ name: 'size-S' }], milestone: { title: 'M1' } },
  { number: 2, title: 'b', labels: [], milestone: { title: 'M2' } },
];
const state = { tickets, search: '', filter: 'all', milestone: '', repo: 'o/r' };

test('test_single_backlog__plan_renders_exactly_one_panel', () => {
  const mount = { innerHTML: '', querySelector(sel) { return /plan\.backlog-panel/.test(sel) && this.innerHTML ? {} : null; }, querySelectorAll: () => [] };
  globalThis.document = { getElementById: (id) => (id === 'plan-backlog-mount' ? mount : null) };
  globalThis._smgmtRepo = () => 'o/r';
  planBacklogRender(tickets);
  planBacklogRender(tickets); // re-render must not duplicate
  assert.equal((mount.innerHTML.match(/data-ref="plan\.backlog-panel"/g) || []).length, 1);
  assert.doesNotMatch(mount.innerHTML, /source for planning/);
  delete globalThis.document;
});

test('test_single_backlog__panel_contains_all_moved_controls', () => {
  const h = planBacklogPanelHtml(state);
  for (const s of ['S', 'M', 'L', 'XL']) assert.match(h, new RegExp(`data-filter="${s}"`));
  assert.match(h, /data-filter="unestimated"/);
  assert.match(h, /data-bl-action="estimate"[^>]*>Estimate unsized/);
  assert.match(h, /data-bl-action="cleanup"[^>]*>Clean up backlog/);
  assert.match(h, /<select class="plan-bl-ms"[^>]*aria-label="Filter by milestone"/);
  assert.match(h, /<option value="M1">/);
});

test('test_single_backlog__moved_controls_call_same_api', async () => {
  const calls = []; let cleaned = 0;
  globalThis.fetch = async (url, opts) => { calls.push([String(url), (opts || {}).method]); return { ok: true }; };
  globalThis._smgmtRepo = () => 'o/r';
  globalThis._smgmtShowToast = () => {};
  globalThis._blCleanupBacklog = () => { cleaned++; };
  let click;
  const doc = { addEventListener: (ev, fn) => { if (ev === 'click') click = fn; }, querySelectorAll: () => [] };
  planBacklogInit(doc);
  const ev = (act) => ({
    preventDefault() {},
    target: { closest: (s) => (s === '[data-bl-action]' ? { dataset: { blAction: act } } : null) },
  });
  // seed backlog state via render
  const mount = { innerHTML: '', querySelector: () => null, querySelectorAll: () => [] };
  globalThis.document = { getElementById: () => mount };
  planBacklogRender(tickets);
  click(ev('estimate'));
  await new Promise((r) => setTimeout(r, 10));
  assert.deepEqual(calls, [['/api/issues/2/estimate?repo=o%2Fr', 'POST']]);
  click(ev('cleanup'));
  assert.equal(cleaned, 1);
  delete globalThis.document;
});
