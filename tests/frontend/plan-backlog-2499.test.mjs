// Behavioral tests for issue #2499 (Plan backlog panel).
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  planFilterTickets, planBacklogPanelHtml, planBacklogListHtml, planBacklogRowHtml,
  planTicketHasAc, PLAN_BACKLOG_FILTERS,
} from '../../apps/dashboard/static/src/sprint-board/plan-backlog.js';

const AC = '## Acceptance Criteria\n- [ ] x';
const T = [
  { number: 11, title: 'Alpha Widget', body: AC, labels: [{ name: 'size-S' }] },
  { number: 12, title: 'Beta gadget', body: 'no criteria here', labels: ['SIT', 'size-XL'] },
  { number: 13, title: 'Gamma widget', body: AC, labels: [{ name: 'SIT' }] },
];
const nums = (a) => a.map((t) => t.number);

test('panel carries data-ref and lists all tickets', () => {
  const h = planBacklogPanelHtml({ tickets: T, search: '', filter: 'all' });
  assert.match(h, /data-ref="plan\.backlog-panel"/);
  for (const t of T) assert.match(h, new RegExp(`data-issue="${t.number}"`));
});

test('search by title (case-insensitive) and number; empty state', () => {
  assert.deepEqual(nums(planFilterTickets(T, 'WIDGET', 'all')), [11, 13]);
  assert.deepEqual(nums(planFilterTickets(T, '12', 'all')), [12]);
  assert.deepEqual(nums(planFilterTickets(T, '', 'all')), [11, 12, 13]);
  assert.match(planBacklogListHtml(T, 'zzz', 'all'), /data-ref-role="empty"/);
});

test('chips: four, exactly one active, All default (#3057: No estimate replaces SIT)', () => {
  assert.deepEqual(PLAN_BACKLOG_FILTERS, ['all', 'ready', 'needs-ac', 'unestimated']);
  for (const f of PLAN_BACKLOG_FILTERS) {
    const h = planBacklogPanelHtml({ tickets: T, search: '', filter: f, size: '' });
    assert.equal((h.match(/plan-bl-chip is-active/g) || []).length, 1);
    assert.match(h, new RegExp(`is-active" data-filter="${f}"`));
  }
});

test('chip filters and combination with search', () => {
  assert.deepEqual(nums(planFilterTickets(T, '', 'ready')), [11, 13]);
  assert.deepEqual(nums(planFilterTickets(T, '', 'needs-ac')), [12]);
  assert.deepEqual(nums(planFilterTickets(T, '', 'unestimated')), [13]);
  assert.deepEqual(nums(planFilterTickets(T, 'gamma', 'unestimated')), [13]);
  assert.deepEqual(nums(planFilterTickets(T, 'alpha', 'unestimated')), []);
});

test('row shows AC and size chips, no drag handle (#3057)', () => {
  const a = planBacklogRowHtml(T[0]);
  assert.match(a, /data-ac="present"/); assert.match(a, /data-size="S"/);
  assert.doesNotMatch(a, /draggable|drag-handle/);
  const b = planBacklogRowHtml(T[1]);
  assert.match(b, /data-ac="missing"/); assert.match(b, /data-size="XL"/);
  assert.match(planBacklogRowHtml({ number: 1, title: 't', labels: [] }), /data-size=""/);
  assert.equal(planTicketHasAc(T[1]), false);
});
