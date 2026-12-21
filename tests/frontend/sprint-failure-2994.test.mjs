// Behavioral tests for issue #2994 (sprint-level wrap-up failure).
import test from 'node:test';
import assert from 'node:assert/strict';
import { runHeaderHtml, sprintFailureHtml } from '../../apps/dashboard/static/src/run/run-header.js';
import { deriveRows } from '../../apps/dashboard/static/src/run/run-tickets.js';

const run = (o = {}) => ({
  run_id: 'r1', status: 'failed', sprint_label: 'sprint-9', failed_step: 'full_suite',
  error: 'baseline gate refused: ...', failed_issue: null,
  sprint_sfx: null,
  sprint_failure: { step: 'full_suite', message: 'Full suite: 4 new failures', log_path: '/tmp/g.log' },
  ticket_statuses: [{ issue: 1, status: 'done' }, { issue: 2, status: 'done' }],
  outcomes: [
    { issue: 2, step: 'coder', ok: true, duration_s: 5 },
    { issue: 2, step: 'tester', ok: true, duration_s: 6 },
  ], ...o,
});

test('Run header shows sprint failure with log link', () => {
  const h = runHeaderHtml(run());
  assert.match(h, /Full suite: 4 new failures/);
  assert.match(h, /href="\/api\/sprints\/dispatch\/r1\/sprint-log"/);
  assert.equal(sprintFailureHtml(run({ sprint_failure: null })), '');
});

test('last ticket drawer rows show its own passed steps, not the sprint failure', () => {
  const rows = deriveRows(run());
  const last = rows[rows.length - 1];
  assert.equal(last.issue, 2);
  assert.equal(last.failed, false);
  assert.equal(last.reason, '');
  assert.deepEqual(last.steps.map((s) => s.state), last.steps.map((s) => s.name === 'coder' || s.name === 'tester' ? 'ok' : s.state));
  assert.ok(last.steps.filter((s) => s.name === 'coder' || s.name === 'tester').every((s) => s.state === 'ok'));
});

test('a genuinely failed ticket is not given the sprint failure reason', () => {
  const r = run({ ticket_statuses: [{ issue: 1, status: 'failed' }], outcomes: [] });
  const row = deriveRows(r)[0];
  assert.equal(row.failedStep, 'coder');
  assert.equal(row.reason, 'Step failed');
});
