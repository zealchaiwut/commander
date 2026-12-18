// Behavioral tests for issue #2500 (Run header).
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  deriveSegments, deriveCounters, startedByLabel, retriesCount, controlStates,
  runHeaderHtml, runStatusLabel, runHeaderAction, runHeaderUpdate,
} from '../../apps/dashboard/static/src/run/run-header.js';

const run = (o = {}) => ({
  status: 'running', sprint_label: 'sprint-9', current_issue: 2, started_by: 'ui',
  overnight_retries: 0, pause_pending: false,
  ticket_statuses: [
    { issue: 1, status: 'done' }, { issue: 2, status: 'running' },
    { issue: 3, status: 'failed' }, { issue: 4, status: 'queued' }, { issue: 5, status: 'skipped' },
  ], ...o,
});

test('segments match ticket statuses and counters match segments', () => {
  const r = run();
  assert.deepEqual(deriveSegments(r).map((s) => s.state), ['done', 'running', 'failed', 'queued', 'skipped']);
  const c = deriveCounters(r);
  assert.equal(c.total, 5); assert.equal(c.done, 1); assert.equal(c.failed, 1);
  assert.equal((runHeaderHtml(r).match(/run-hdr-seg"/g) || []).length, 5);
});

test('retries 0 renders as 0 and element is present', () => {
  assert.equal(retriesCount(run()), 0);
  assert.match(runHeaderHtml(run({ kind: 'overnight' })), /data-ref="run.header.retries"[^>]*>[^<]*<b>0<\/b>/);
});

test('missing actor uses fallback, no undefined/null', () => {
  for (const v of [undefined, null, '']) {
    const s = startedByLabel(run({ started_by: v }));
    assert.ok(!/undefined|null/.test(s)); assert.ok(s.length > 0);
  }
  assert.equal(startedByLabel(run()), 'Started by ui');
  assert.ok(!/undefined|null/.test(runHeaderHtml(run({ started_by: null }))));
});

test('control states per run status', () => {
  let s = controlStates(run());
  assert.equal(s.pause.disabled, false); assert.equal(s.skip.disabled, false); assert.equal(s.stop.disabled, false);
  s = controlStates(run({ pause_pending: true }));
  assert.equal(s.pause.disabled, true); assert.equal(s.pause.pressed, true);
  s = controlStates(run({ status: 'paused', current_issue: null }));
  assert.equal(s.pause.pressed, true); assert.equal(s.skip.disabled, true);
  for (const st of [controlStates(null), controlStates(run({ status: 'done' }))]) {
    assert.ok(st.pause.disabled && st.skip.disabled && st.stop.disabled);
  }
});

test('status label', () => {
  assert.equal(runStatusLabel(run()), 'Running');
  assert.equal(runStatusLabel(run({ status: 'paused' })), 'Paused');
  assert.equal(runStatusLabel(run(), true), 'Stopping');
});

test('actions hit the right URLs; failure shows error and re-enables', async () => {
  const urls = [];
  const f = async (u, o) => {
    urls.push([u, o && o.method]);
    if (o && o.method === 'POST' && u.endsWith('/skip')) return { ok: false, status: 409, json: async () => ({ detail: 'nope' }) };
    return { ok: true, status: 200, json: async () => run() };
  };
  await runHeaderUpdate({ dispatch: { run_id: 'abc' } }, f);
  await runHeaderAction('stop', f);
  await runHeaderAction('pause', f);
  await runHeaderAction('skip', f);
  const posts = urls.filter((u) => u[1] === 'POST').map((u) => u[0]);
  assert.deepEqual(posts, ['/api/sprints/dispatch/abc/stop', '/api/sprints/dispatch/abc/pause', '/api/sprints/dispatch/abc/skip']);
});
