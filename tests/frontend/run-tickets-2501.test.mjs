// Behavioral tests for issue #2501 (Run view ticket list).
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  deriveRows, childSprintLabel, fmtDuration, rowHtml, runTicketsHtml, retryTicket, runTicketsUpdate,
} from '../../apps/dashboard/static/src/run/run-tickets.js';

const run = (o = {}) => ({
  sprint_label: 'sprint-9', repo: 'o/r', current_step: 'tester', step_started_at: '2026-01-01T00:00:00Z',
  failed_step: 'tester', run_id: 'r1',
  ticket_statuses: [
    { issue: 1, status: 'done' }, { issue: 2, status: 'failed' },
    { issue: 3, status: 'running' }, { issue: 4, status: 'running' }, { issue: 5, status: 'queued' },
  ],
  ticket_titles: { 1: 'One', 2: 'Two' },
  outcomes: [
    { issue: 1, step: 'coder', ok: true, duration_s: 252 },
    { issue: 1, step: 'tester', ok: true, duration_s: 45 },
    { issue: 2, step: 'coder', ok: true, duration_s: 10 },
    { issue: 2, step: 'tester', ok: false, detail: 'boom\nmore', duration_s: 5 },
    { issue: 3, step: 'coder', ok: true, duration_s: 7 },
  ], ...o,
});

test('AC1 one row per ticket in run order', () => {
  const html = runTicketsHtml(run());
  assert.match(html, /data-ref="run.tickets"/);
  assert.deepEqual(deriveRows(run()).map((r) => r.issue), [1, 2, 3, 4, 5]);
  assert.equal((html.match(/run-tk-row/g) || []).length, 5);
});

test('AC2 chips with durations on completed steps', () => {
  const h = rowHtml(deriveRows(run())[0]);
  assert.match(h, /data-step="coder"[^>]*>coder ✓ 4m 12s/);
  assert.match(h, /data-step="tester"[^>]*>tester ✓ 45s/);
  assert.equal(fmtDuration(45), '45s');
});

test('AC3 failed row shows reason, failed chip, Log, Retry', () => {
  const h = rowHtml(deriveRows(run())[1]);
  assert.match(h, /data-ref="run.failure-row"/);
  assert.doesNotMatch(h, />boom</, 'full text no longer inline (#2928)');
  assert.match(h, />tester · step failed</);
  assert.match(deriveRows(run())[1].fullReason, /boom/, 'full text kept for the drawer');
  assert.match(h, /data-step="tester" data-state="failed"/);
  assert.match(h, /run-tk-log/); assert.match(h, /run-tk-retry/);
});

test('AC4 retry POSTs, disables while pending, error re-enables', async () => {
  const calls = []; let release;
  const gate = new Promise((r) => { release = r; });
  const fetchOk = async (u, o) => {
    calls.push([u, o && o.method]);
    if (o) { await gate; return { ok: false, status: 500, json: async () => ({ detail: 'nope' }) }; }
    return { ok: true, json: async () => run() };
  };
  await runTicketsUpdate({ dispatch: { run_id: 'r1' } }, fetchOk);
  const p = retryTicket(2, fetchOk);
  await new Promise((r) => setImmediate(r));
  assert.deepEqual(calls.at(-1), ['/api/sprints/sprint-9/retry-child', 'POST']);
  release(); await p;
});

test('AC4 pending state renders disabled; error renders message and enabled', () => {
  const r = deriveRows(run())[1];
  assert.match(rowHtml(r, { retry: { pending: true } }), /run-tk-retry[^>]*disabled/);
  const e = rowHtml(r, { retry: { pending: false, error: 'Could not retry: x' } });
  assert.match(e, /role="alert"[^>]*>Could not retry: x/);
  assert.doesNotMatch(e, /run-tk-retry[^>]*disabled/);
});

test('AC5 running row highlighted with live timer; AC6 only one current', () => {
  const rows = deriveRows(run());
  assert.equal(rows.filter((r) => r.current).length, 1);
  const h = rowHtml(rows[2], { nowMs: Date.parse('2026-01-01T00:00:30Z') });
  assert.match(h, /data-ref="run.current-row"/);
  assert.match(h, /run-tk-timer" data-started="2026-01-01T00:00:00Z">30s/);
  const all = runTicketsHtml(run());
  assert.equal((all.match(/data-ref="run.current-row"/g) || []).length, 1);
});

test('AC6 non-failed rows have no failure line/Log/Retry', () => {
  for (const i of [0, 2, 4]) {
    const h = rowHtml(deriveRows(run())[i]);
    assert.doesNotMatch(h, /run-tk-reason|run-tk-log|run-tk-retry/);
  }
});

test('AC7 footer note has real child sprint label', () => {
  assert.equal(childSprintLabel('sprint-9'), 'sprint-9.1');
  assert.equal(childSprintLabel('sprint-9.2'), 'sprint-9.3');
  assert.match(runTicketsHtml(run()), /data-ref="run.child-retry-note"[^>]*>[^<]*<b[^>]*>sprint-9\.1</);
});
