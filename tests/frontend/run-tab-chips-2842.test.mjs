// Behavioral tests for issue #2842 (Run tab step chips, groups, log card).
import test from 'node:test';
import assert from 'node:assert/strict';
import { runTicketsHtml, timelineHtml, rowHtml, deriveRows } from '../../apps/dashboard/static/src/run/run-tickets.js';
import { runLogEventsUpdate, runLogEventsStop } from '../../apps/dashboard/static/src/run/run-log-events.js';

const run = () => ({
  sprint_label: 'sprint-9', repo: 'o/r', current_step: 'tester', step_started_at: '2026-01-01T00:00:00Z',
  ticket_statuses: [
    { issue: 1, status: 'done' }, { issue: 2, status: 'done' }, { issue: 3, status: 'failed' },
    { issue: 4, status: 'running' }, { issue: 5, status: 'queued' }, { issue: 6, status: 'queued' },
  ],
  ticket_titles: { 4: 'Running one', 5: 'Next up' },
  outcomes: [
    { issue: 1, step: 'coder', ok: true, duration_s: 60 }, { issue: 2, step: 'coder', ok: true, duration_s: 60 },
    { issue: 3, step: 'coder', ok: false, detail: 'heartbeat expired', duration_s: 5 },
    { issue: 4, step: 'coder', ok: true, duration_s: 90 },
  ],
});
const count = (h, re) => (h.match(re) || []).length;

test('AC1 one row per ticket with chips; running row highlighted', () => {
  const h = runTicketsHtml(run(), { expanded: { done: true, queued: true } });
  assert.equal(count(h, /class="row run-tk-row/g), 6);
  assert.match(h, /run-tk-current/);
  assert.match(h, /data-issue="4"[^>]*>|data-issue="4"/);
  assert.match(h, /data-step="coder" data-state="ok"/);
  assert.match(h, /data-step="tester" data-state="running"/);
  assert.match(h, /run-tk-timer/);
});

test('AC2 filters change visible rows and counts', () => {
  const all = runTicketsHtml(run(), { filter: 'all', expanded: { done: true, queued: true } });
  assert.match(all, /data-filter="failed"[^>]*>Failed <span class="run-tk-count">1</);
  assert.match(all, /data-filter="queued"[^>]*>Queued <span class="run-tk-count">2</);
  const f = runTicketsHtml(run(), { filter: 'failed' });
  assert.equal(count(f, /class="row run-tk-row/g), 1);
  assert.match(f, /data-issue="3"/);
  const q = runTicketsHtml(run(), { filter: 'queued' });
  assert.equal(count(q, /class="row run-tk-row/g), 2);
});

test('AC3 done group collapses to one row and expands; queued tickets listed in full', () => {
  const c = runTicketsHtml(run());
  assert.equal(count(c, /run-tk-group"/g), 1); // done group only; queued are individual rows
  assert.match(c, /data-group="done"/);
  assert.doesNotMatch(c, /data-group="queued"/);
  assert.doesNotMatch(c, /data-issue="1"/);
  assert.match(c, /data-issue="5"/); assert.match(c, /data-issue="6"/);
  assert.match(c, /Next up/);
  assert.doesNotMatch(c, /Up next:/);
  const e = runTicketsHtml(run(), { expanded: { done: true } });
  assert.match(e, /data-issue="1"/); assert.match(e, /data-issue="2"/);
  assert.doesNotMatch(e, /data-group="done"/);
});

test('AC4 log card requests dispatch log endpoint for current ticket/agent and appends lines', async () => {
  const mounts = {
    'run-log-mount': { firstChild: null, _h: '', set innerHTML(v) { this._h = v; this.firstChild = v ? {} : null; this.body.textContent = ''; },
      body: { textContent: '', scrollHeight: 0, scrollTop: 0, clientHeight: 0 }, querySelector() { return this.body; } },
    'run-events-mount': { firstChild: null, set innerHTML(v) { this.firstChild = {}; } },
  };
  globalThis.document = { getElementById: (id) => mounts[id] || null };
  const urls = [];
  const f = async (u) => {
    urls.push(u);
    if (u.endsWith('/events')) return { ok: true, json: async () => ({ events: [] }) };
    if (u.includes('/api/sprints/dispatch/r1/log')) return { ok: true, text: async () => 'line1\nline2' };
    return { ok: true, json: async () => ({ status: 'running', sprint_label: 'sprint-9', current_issue: 4, current_step: 'tester', repo: 'o/r', run_id: 'r1' }) };
  };
  await runLogEventsUpdate({ dispatch: { run_id: 'r1' } }, f);
  await new Promise((r) => setImmediate(r));
  runLogEventsStop();
  delete globalThis.document;
  assert.ok(urls.includes('/api/sprints/dispatch/r1/log?issue=4&step=tester&tail=200'), urls.join(','));
  assert.equal(mounts['run-log-mount'].body.textContent, 'line1\nline2');
});

test('AC6 step with no data renders no timeline bar', () => {
  assert.equal(timelineHtml([{ name: 'coder', state: 'pending' }, { name: 'tester', state: 'pending' }]), '');
  assert.equal(timelineHtml([{ name: 'coder', state: 'ok', duration: 0 }]), '');
  assert.match(timelineHtml([{ name: 'coder', state: 'ok', duration: 10 }]), /run-tk-timeline/);
  const h = rowHtml(deriveRows({ ticket_statuses: [{ issue: 9, status: 'queued' }], outcomes: [] })[0]);
  assert.doesNotMatch(h, /run-tk-timeline/);
  assert.doesNotMatch(h, /\b0s\b/);
});
