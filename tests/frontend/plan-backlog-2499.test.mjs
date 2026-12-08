// Behavioral tests for issue #2499 (Plan backlog panel).
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  planFilterTickets, planBacklogPanelHtml, planBacklogListHtml, planBacklogRowHtml,
  planDropTarget, planDropTicket, planTicketHasAc, PLAN_BACKLOG_FILTERS,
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

test('chips: four, exactly one active, All default', () => {
  assert.deepEqual(PLAN_BACKLOG_FILTERS, ['all', 'ready', 'needs-ac', 'sit']);
  for (const f of PLAN_BACKLOG_FILTERS) {
    const h = planBacklogPanelHtml({ tickets: T, search: '', filter: f });
    assert.equal((h.match(/is-active/g) || []).length, 1);
    assert.match(h, new RegExp(`is-active" data-filter="${f}"`));
  }
});

test('chip filters and combination with search', () => {
  assert.deepEqual(nums(planFilterTickets(T, '', 'ready')), [11, 13]);
  assert.deepEqual(nums(planFilterTickets(T, '', 'needs-ac')), [12]);
  assert.deepEqual(nums(planFilterTickets(T, '', 'sit')), [12, 13]);
  assert.deepEqual(nums(planFilterTickets(T, 'gamma', 'sit')), [13]);
  assert.deepEqual(nums(planFilterTickets(T, 'alpha', 'sit')), []);
});

test('row shows AC and size chips, drag handle', () => {
  const a = planBacklogRowHtml(T[0]);
  assert.match(a, /data-ac="present"/); assert.match(a, /data-size="S"/);
  assert.match(a, /draggable="true"/); assert.match(a, /drag-handle/);
  const b = planBacklogRowHtml(T[1]);
  assert.match(b, /data-ac="missing"/); assert.match(b, /data-size="XL"/);
  assert.match(planBacklogRowHtml({ number: 1, title: 't', labels: [] }), /data-size=""/);
  assert.equal(planTicketHasAc(T[1]), false);
});

function unit(ref, label, rowTops) {
  const rows = rowTops.map((top, i) => ({ dataset: { issue: String(100 + i) },
    getBoundingClientRect: () => ({ top, height: 20 }) }));
  return {
    querySelector(sel) {
      if (sel.includes('plan.sprint')) return ref ? {} : null;
      if (sel === '[data-label]') return { dataset: { label } };
      return null;
    },
    querySelectorAll: () => rows,
  };
}

test('drop target: draft sprint gives label+index; non-draft rejected', () => {
  const d = unit('plan.sprint-row-ready', 'sprint-9', [0, 20, 40]);
  assert.deepEqual(planDropTarget(d, 25), { label: 'sprint-9', index: 1, existing: [100, 101, 102] });
  assert.equal(planDropTarget(d, 5).index, 0);
  assert.equal(planDropTarget(d, 500).index, 3);
  assert.equal(planDropTarget(unit(null, 'sprint-8', [0]), 5), null);
});

const spy = (failOn) => {
  const calls = [];
  const f = async (url, o) => {
    calls.push({ url, body: JSON.parse(o.body) });
    return failOn && failOn(url, calls.length)
      ? { ok: false, status: 500, json: async () => ({ detail: 'boom' }) }
      : { ok: true, status: 200, json: async () => ({}) };
  };
  return { f, calls };
};

test('drop adds via assign API then reorders at position', async () => {
  const { f, calls } = spy();
  const r = await planDropTicket({ issue: 7, label: 'sprint-9', index: 1, existing: [100, 101], repo: 'o/r', fetch: f });
  assert.equal(r.ok, true);
  assert.equal(calls[0].url, '/api/sprint-planning/assign');
  assert.deepEqual(calls[0].body, { issue: 7, sprint_label: 'sprint-9' });
  assert.equal(calls[1].url, '/api/sprints/sprint-9/tickets/reorder');
  assert.deepEqual(calls[1].body.issue_numbers, [100, 7, 101]);
});

test('drop at end performs no reorder call', async () => {
  const { f, calls } = spy();
  await planDropTicket({ issue: 7, label: 's-1', index: 2, existing: [100, 101], repo: 'o/r', fetch: f });
  assert.equal(calls.length, 1);
});

test('assign failure -> error, no reorder', async () => {
  const { f, calls } = spy(() => true);
  const r = await planDropTicket({ issue: 7, label: 's-1', index: 0, existing: [1], repo: 'o/r', fetch: f });
  assert.equal(r.ok, false); assert.match(r.error, /boom/); assert.equal(calls.length, 1);
});

test('reorder failure -> error and assignment rolled back', async () => {
  const { f, calls } = spy((u) => u.includes('reorder'));
  const r = await planDropTicket({ issue: 7, label: 's-1', index: 0, existing: [1], repo: 'o/r', fetch: f });
  assert.equal(r.ok, false);
  assert.equal(calls.length, 3);
  assert.equal(calls[2].url, '/api/sprint-planning/assign');
  assert.equal(calls[2].body.sprint, null);
});
