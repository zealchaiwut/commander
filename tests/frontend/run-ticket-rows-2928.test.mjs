// Behavioral tests for issue #2928 (restyle run ticket rows / failure rows).
import test from 'node:test';
import assert from 'node:assert/strict';
import * as M from '../../apps/dashboard/static/src/run/run-tickets.js';
const { deriveRows, rowHtml, runTicketsHtml, failureLine } = M;

const run = (o = {}) => ({
  sprint_label: 'sprint-9', repo: 'o/r', current_step: 'tester', run_id: 'r1',
  ticket_statuses: [
    { issue: 1, status: 'done' }, { issue: 2, status: 'done' }, { issue: 3, status: 'done' }, { issue: 4, status: 'done' },
    { issue: 5, status: 'failed' }, { issue: 6, status: 'running' }, { issue: 7, status: 'queued' },
  ],
  ticket_titles: { 5: 'Five' },
  outcomes: [
    { issue: 1, step: 'coder', ok: true, duration_s: 10 }, { issue: 1, step: 'tester', ok: true, duration_s: 20 },
    { issue: 5, step: 'coder', ok: true, duration_s: 10 },
    { issue: 5, step: 'tester', ok: false, duration_s: 5, detail: 'FAILED tests/test_x.py::test_foo - AssertionError\nlong trace line 2\nmore' },
    { issue: 6, step: 'coder', ok: true, duration_s: 7 },
    { issue: 7, step: 'tester', ok: false, duration_s: 3, detail: 'x' },
  ], ...o,
});

test('AC1/2 no timeline bars in any row state', () => {
  const html = runTicketsHtml(run(), { expanded: { done: true } });
  assert.doesNotMatch(html, /run-tk-timeline|run-tk-seg|run\.timeline/);
  assert.equal(M.timelineHtml, undefined);
  for (const r of deriveRows(run())) assert.doesNotMatch(rowHtml(r), /run-tk-seg|run-tk-timeline/);
});

test('AC3 failed row shows single short line step · category · test, no wrap', () => {
  const r = deriveRows(run()).find((x) => x.issue === 5);
  assert.equal(r.failureLine, 'tester · test failure · test_foo');
  const html = rowHtml(r);
  assert.match(html, /run-tk-reason"[^>]*white-space:nowrap;overflow:hidden;text-overflow:ellipsis[^>]*>tester · test failure · test_foo</);
  assert.equal(failureLine('coder', 'boom', 'timeout'), 'coder · timeout');
});

test('AC4 full failure text not inline; available for the drawer', () => {
  const r = deriveRows(run()).find((x) => x.issue === 5);
  const html = rowHtml(r, { logAttrs: 'data-fd-reason="x"' });
  assert.doesNotMatch(html, /long trace line 2|AssertionError/);
  assert.match(r.fullReason, /long trace line 2/);
});

test('AC5 retry queued label without queued badge or tester ✕', () => {
  const r = deriveRows(run()).find((x) => x.issue === 7);
  assert.equal(r.retryQueued, true);
  const html = rowHtml(r);
  assert.match(html, /retry queued \(7\.1\)/);
  assert.doesNotMatch(html, /tester ✕|queued<\/span>\s*$/);
  assert.doesNotMatch(html, /tester/);
});

test('AC6 consecutive done tickets group, expand and collapse', () => {
  const collapsed = runTicketsHtml(run());
  assert.match(collapsed, /4 done/);
  assert.match(collapsed, /Expand/);
  assert.equal((collapsed.match(/data-issue="[1-4]"/g) || []).length, 0);
  const open = runTicketsHtml(run(), { expanded: { done: true } });
  assert.equal((open.match(/data-issue="[1-4]"/g) || []).length, 4);
  assert.match(open, /Collapse/);
  assert.equal(runTicketsHtml(run(), { expanded: { done: false } }).match(/data-issue="[1-4]"/), null);
});

test('AC7 rendering makes no requests', () => {
  const orig = globalThis.fetch; let n = 0;
  globalThis.fetch = () => { n++; throw new Error('fetch'); };
  try { runTicketsHtml(run(), { expanded: { done: true } }); } finally { globalThis.fetch = orig; }
  assert.equal(n, 0);
});

test('AC8 existing behaviour: statuses/data attrs retained', () => {
  const html = runTicketsHtml(run(), { expanded: { done: true } });
  assert.match(html, /data-issue="5" data-status="failed"/);
  assert.match(html, /data-issue="6" data-status="running"/);
  assert.match(html, /run-tk-failed/);
});
