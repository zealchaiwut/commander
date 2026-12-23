// Behavioral tests for issue #2844 (Plan: actions menu, one backlog, refresh keeps input).
import test from 'node:test';
import assert from 'node:assert/strict';
import { planSprintRowHtml, planRowsInit, planCommandFor } from '../../apps/dashboard/static/src/sprint-board/plan-rows.js';
import { planBacklogPanelHtml } from '../../apps/dashboard/static/src/sprint-board/plan-backlog.js';
import { planNotReadyHtml } from '../../apps/dashboard/static/src/sprint-board/plan-not-ready.js';
import { planAutoRefresh, planRefreshShouldSkip } from '../../apps/dashboard/static/src/sprint-board/plan-refresh.js';
import { planSizeChipText } from '../../apps/dashboard/static/src/sprint-board/plan-readiness.js';

test('test_plan_actions__menu_items_and_copy_writes_curl', async () => {
  const html = planSprintRowHtml('sprint-7', { state: 'ready', display: 'Sprint 7', ticketCount: 2, live: null, canDelete: true });
  const items = [...html.matchAll(/data-menu-action="([^"]+)"/g)].map((m) => m[1]);
  assert.deepEqual(items, ['edit', 'move-to-backlog', 'preflight', 'reconcile', 'copy-dispatch', 'copy-overnight', 'delete']);

  // Drive the real click handler with a fake document and stubbed clipboard.
  const written = []; const toasts = [];
  globalThis._copyTextWithFallback = async (t) => { written.push(t); };
  globalThis._smgmtRepo = () => 'owner/repo';
  globalThis._smgmtShowToast = (m) => toasts.push(m);
  let handler;
  const doc = { addEventListener: (ev, fn) => { if (ev === 'click') handler = fn; } };
  planRowsInit(doc);
  for (const act of ['copy-dispatch', 'copy-overnight']) {
    const item = { disabled: false, dataset: { menuAction: act, label: 'sprint-7' } };
    handler({ target: { closest: (s) => (s === '[data-menu-trigger]' ? null : s === '[data-menu-action]' ? item : null) } });
    await new Promise((r) => setTimeout(r, 0));
  }
  assert.equal(written.length, 2);
  assert.match(written[0], /^curl .*\/api\/sprints\/sprint-7\/dispatch/);
  assert.match(written[1], /\/api\/sprints\/sprint-7\/overnight/);
  for (const w of written) { assert.ok(w.includes('sprint-7')); assert.ok(w.includes('owner/repo')); }
  assert.equal(toasts.length, 2);
  assert.ok(planCommandFor('dispatch', 'x', 'o/r', '').includes('o/r'));
});

test('test_plan_actions__one_backlog_panel', () => {
  const h = planBacklogPanelHtml({ tickets: [{ number: 1, title: 'a', labels: [] }], search: '', filter: 'all', milestone: '', repo: 'o/r' });
  assert.equal((h.match(/data-ref="plan\.backlog-panel"/g) || []).length, 1);
  assert.doesNotMatch(h, /Suggest fill|Estimate unsized|Clean up backlog/);
  assert.match(h, /Showing 1 of 1/);
  assert.match(h, /use Bulk create/);
});

test('test_plan_actions__13_tickets_render_5_rows_and_show_8_more', () => {
  const tickets = Array.from({ length: 13 }, (_, i) => ({ number: 100 + i, id: 100 + i, title: `t${i}`, size: 'L' }));
  const html = planNotReadyHtml('sprint-7', { display: 'Sprint 7', pf: { dag: { tickets }, warnings: {} } });
  assert.equal((html.match(/class="plan-ticket-row"/g) || []).length, 5);
  assert.match(html, /Show 8 more/);
  assert.equal(planSizeChipText('L', () => 45), 'L, 45m');
  assert.match(html, /L, \d+m/);
});

test('test_plan_actions__refresh_tick_keeps_focus_input_and_scroll', async () => {
  const input = { tagName: 'INPUT', value: 'typed', isContentEditable: false };
  const doc = { activeElement: input, scrollTop: 240 };
  let ran = 0;
  const did = await planAutoRefresh(async () => { ran++; doc.scrollTop = 0; input.value = ''; }, { doc, now: 1e6, lastScrollAt: 0 });
  assert.equal(did, false);
  assert.equal(ran, 0);
  assert.equal(doc.activeElement, input);
  assert.equal(input.value, 'typed');
  assert.equal(doc.scrollTop, 240);
  // recent scroll skips; old scroll and no focus runs
  assert.equal(planRefreshShouldSkip({ activeElement: null, lastScrollAt: 995000, now: 1e6 }), true);
  assert.equal(planRefreshShouldSkip({ activeElement: null, lastScrollAt: 980000, now: 1e6 }), false);
});
