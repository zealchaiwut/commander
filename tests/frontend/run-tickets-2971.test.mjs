// Behavioral tests for issue #2971 (Run ticket rows match canvas).
import test from 'node:test';
import assert from 'node:assert/strict';
import { deriveRows, rowHtml, runTicketsHtml, failureSummary } from '../../apps/dashboard/static/src/run/run-tickets.js';

const FULL = 'gate: tests_failed\nFAILED tests/test_foo.py::test_foo - AssertionError\nlots more detail here';
const run = (statuses, outcomes = [], o = {}) => ({
  sprint_label: 'sprint-9', repo: 'o/r', current_step: 'tester', failed_step: 'tester', run_id: 'r1',
  ticket_statuses: statuses, ticket_titles: {}, outcomes, ...o,
});
const failedRun = () => run([{ issue: 2, status: 'failed' }], [
  { issue: 2, step: 'coder', ok: true }, { issue: 2, step: 'tester', ok: false, detail: FULL }]);

test('AC1 no per-ticket timeline bars in rows', () => {
  const html = runTicketsHtml(run([{ issue: 1, status: 'done' }, { issue: 3, status: 'running' }], [{ issue: 1, step: 'coder', ok: true }]));
  assert.doesNotMatch(html, /run-tk-timeline|run-tl|timeline/i);
});

test('AC2 failure row shows single truncated one-liner step · category · test', () => {
  const [r] = deriveRows(failedRun());
  assert.equal(r.summary, 'tester · test failure · test_foo');
  const html = rowHtml(r);
  assert.match(html, /class="run-tk-reason"[^>]*white-space:nowrap[^>]*text-overflow:ellipsis[^>]*>tester · test failure · test_foo</);
  assert.doesNotMatch(html.replace(/data-fd-reason="[^"]*"/, ''), /lots more detail/);
});

test('AC2 failureSummary omits unknown parts', () => {
  assert.equal(failureSummary('coder', 'boom'), 'coder · failure');
});

test('AC3 full failure text reaches the drawer trigger', () => {
  const html = runTicketsHtml(failedRun(), {
    logAttrs: (r) => `data-fd-reason="${r.reason.replace(/"/g, '&quot;')}"`,
  });
  const [r] = deriveRows(failedRun());
  assert.equal(r.reason, FULL);
  assert.ok(html.includes('data-fd-reason='));
  assert.ok(html.includes('lots more detail here'));
});

test('AC4 queued ticket after failure shows retry queued (N.1), no plain queued, no tester x', () => {
  const rr = run([{ issue: 5, status: 'queued' }], [
    { issue: 5, step: 'coder', ok: true }, { issue: 5, step: 'tester', ok: false, detail: 'x' }]);
  const [r] = deriveRows(rr);
  assert.equal(r.retryQueued, 'retry queued (1.1)');
  const html = rowHtml(r);
  assert.match(html, /retry queued \(1\.1\)/);
  assert.doesNotMatch(html, />queued</);
  assert.doesNotMatch(html, /✕|failed/);
  const compact = rowHtml(r, { compact: true });
  assert.match(compact, /retry queued \(1\.1\)/);
});

test('AC5 retry started or finished no longer shows retry queued', () => {
  for (const status of ['running', 'done', 'failed']) {
    const [r] = deriveRows(run([{ issue: 5, status }], [{ issue: 5, step: 'tester', ok: false, detail: 'x' }]));
    assert.equal(r.retryQueued, '');
    assert.doesNotMatch(rowHtml(r), /retry queued/);
  }
  const [fresh] = deriveRows(run([{ issue: 6, status: 'queued' }]));
  assert.equal(fresh.retryQueued, '');
});

const doneRun = () => run([1, 2, 3, 4].map((n) => ({ issue: n, status: 'done' })),
  [1, 2, 3, 4].map((n) => ({ issue: n, step: 'coder', ok: true })));

test('AC6 done tickets collapse into "4 done" with Expand', () => {
  const html = runTicketsHtml(doneRun());
  assert.match(html, /4 done/);
  assert.match(html, /run-tk-expand[^>]*>Expand</);
  assert.equal((html.match(/class="row run-tk-row/g) || []).length, 0);
});

test('AC7 expanded shows individual done rows', () => {
  const html = runTicketsHtml(doneRun(), { expanded: { done: true } });
  assert.equal((html.match(/class="row run-tk-row/g) || []).length, 4);
  assert.doesNotMatch(html, /4 done/);
});
