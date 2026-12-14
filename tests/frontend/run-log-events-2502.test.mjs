// Behavioral tests for issue #2502 (Run log tail, events, idle).
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  isAtBottom, nextScrollTop, logTarget, tailUrl, fullLogUrl, eventRowHtml, eventsHtml,
  logTailShellHtml, applyLogText, idleHtml, pollTail, runLogEventsUpdate,
} from '../../apps/dashboard/static/src/run/run-log-events.js';

const el = (o) => ({ scrollHeight: 1000, scrollTop: 0, clientHeight: 200, ...o });

test('auto-follow at bottom', () => {
  assert.equal(isAtBottom(el({ scrollTop: 800 })), true);
  assert.equal(nextScrollTop(true, 1200), 1200);
});
test('auto-follow paused when scrolled up; resumes at bottom', () => {
  assert.equal(isAtBottom(el({ scrollTop: 300 })), false);
  assert.equal(nextScrollTop(false, 1200), null);
  assert.equal(isAtBottom(el({ scrollTop: 795 })), true);
});
test('applyLogText keeps position when scrolled up, follows when at bottom', () => {
  const mk = (top) => { let t = ''; return { scrollHeight: 1000, scrollTop: top, clientHeight: 200,
    get textContent() { return t; }, set textContent(v) { t = v; this.scrollHeight = 1500; } }; };
  const b = mk(100); applyLogText(b, 'x'); assert.equal(b.scrollTop, 100);
  const c = mk(800); applyLogText(c, 'x'); assert.equal(c.scrollTop, 1500);
});
test('logTarget only for active runs, uses real ids', () => {
  const run = { run_id: 'r1', status: 'running', sprint_label: 's-1', current_issue: 7, current_step: 'coder' };
  assert.deepEqual(logTarget(run), { runId: 'r1', sprint: 's-1', issue: 7, agent: 'coder' });
  assert.equal(logTarget({ ...run, status: 'done' }), null);
  assert.equal(logTarget(null), null);
  assert.equal(tailUrl(logTarget(run)), '/api/sprints/dispatch/r1/log?issue=7&step=coder&tail=200');
  assert.equal(fullLogUrl(logTarget(run)), '/api/sprints/dispatch/r1/log?issue=7&step=coder&tail=100000');
  assert.match(logTailShellHtml(logTarget(run)), /href="\/api\/sprints\/dispatch\/r1\/log\?issue=7&(amp;)?step=coder/);
});
test('event rows distinguishable and escaped', () => {
  const rows = ['dispatched', 'babysitter_reset', 'failure'].map((type) =>
    eventRowHtml({ type, at: '2026-01-01T10:00:00Z', dispatcher: 'ui', message: '<b>x</b>' }));
  rows.forEach((r, i) => assert.match(r, new RegExp(`data-event-type="${['dispatched', 'babysitter_reset', 'failure'][i]}"`)));
  assert.match(rows[0], /Dispatched by/); assert.match(rows[0], /ui/);
  assert.match(rows[1], /Babysitter reset/);
  assert.match(rows[2], /Failure/); assert.match(rows[2], /&lt;b&gt;/);
  assert.doesNotMatch(rows[2], /<b>x/);
});
test('empty events shows empty state', () => {
  const h = eventsHtml([]);
  assert.match(h, /data-ref="run.events"/); assert.match(h, /No events/);
});
test('idle html: last run + next sprint, and empties', () => {
  const h = idleHtml({ last_run: { status: 'done', sprint_label: 'sprint-3', finished_at: 'T' }, next_sprint: { label: 'sprint-4', ticket_count: 2 } });
  assert.match(h, /sprint-3/); assert.match(h, /data-label="sprint-4"/); assert.match(h, /run-idle-run/);
  const e = idleHtml({ last_run: null, next_sprint: null });
  assert.match(e, /No sprint is running/); assert.doesNotMatch(e, /No previous run|No sprint is ready/); // #2841 AC3: one empty message
});
test('no run: no fetch, no polling', async () => {
  const urls = [];
  await runLogEventsUpdate({ dispatch: null }, async (u) => { urls.push(u); return { ok: false }; });
  assert.deepEqual(urls, []);
});
test('pollTail without target does not throw or fetch', async () => {
  const urls = [];
  await pollTail(async (u) => { urls.push(u); return { ok: false }; });
  assert.deepEqual(urls, []);
});
