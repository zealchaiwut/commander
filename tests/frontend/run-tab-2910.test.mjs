// Behavioral tests for issue #2910 (Run tab: one layout, all tickets, live log).
import test from 'node:test';
import assert from 'node:assert/strict';
import { runTicketsHtml, deriveRows } from '../../apps/dashboard/static/src/run/run-tickets.js';
import { runHeaderHtml } from '../../apps/dashboard/static/src/run/run-header.js';
import { logTarget, tailUrl, fullLogUrl, pollTail, runLogEventsUpdate, runLogEventsStop } from '../../apps/dashboard/static/src/run/run-log-events.js';

const mk = (n, extra = {}) => ({
  sprint_label: 'sprint-9', repo: 'o/r', run_id: 'r1', status: 'running', current_issue: 1, current_step: 'coder',
  ticket_statuses: Array.from({ length: n }, (_, i) => ({ issue: i + 1, status: i === 0 ? 'running' : 'queued' })),
  ticket_titles: Object.fromEntries(Array.from({ length: n }, (_, i) => [i + 1, `Title ${i + 1}`])),
  ticket_sizes: Object.fromEntries(Array.from({ length: n }, (_, i) => [i + 1, 'M'])),
  outcomes: [], ...extra,
});

test('AC every queued ticket is listed expanded with title and size chip', () => {
  const html = runTicketsHtml(mk(8));
  assert.equal((html.match(/run-tk-row/g) || []).length, 8);
  for (let i = 2; i <= 8; i++) assert.ok(html.includes(`Title ${i}`));
  assert.equal((html.match(/data-ref="run.ticket-size"/g) || []).length, 8);
});

test('AC queued tickets expanded up to 20, remainder grouped', () => {
  const html = runTicketsHtml(mk(26));
  assert.ok(html.includes('Title 21'));
  assert.ok(!html.includes('Title 22'));
  assert.match(html, /5 more queued/);
});

test('AC header says Overnight only for overnight/queue kinds', () => {
  assert.doesNotMatch(runHeaderHtml(mk(2, { kind: 'dispatch' })), /Overnight/);
  assert.doesNotMatch(runHeaderHtml(mk(2)), /Overnight · retries/);
  assert.match(runHeaderHtml(mk(2, { kind: 'overnight' })), /Overnight · retries/);
  assert.match(runHeaderHtml(mk(2, { kind: 'queue' })), /Overnight · retries/);
});

test('AC log URLs use the dispatch log endpoint', () => {
  const t = logTarget(mk(2));
  assert.equal(t.runId, 'r1');
  assert.match(tailUrl(t), /^\/api\/sprints\/dispatch\/r1\/log\?issue=1&step=coder/);
  assert.match(fullLogUrl(t), /^\/api\/sprints\/dispatch\/r1\/log\?/);
});

test('AC Now panel polls the dispatch log every 3s and renders text', async () => {
  const urls = [];
  const body = { textContent: '', scrollHeight: 0, scrollTop: 0, clientHeight: 0 };
  const mounts = {
    'run-log-mount': { innerHTML: '', firstChild: null, querySelector: () => body },
    'run-events-mount': { innerHTML: '', firstChild: null, querySelector: () => null },
  };
  const origDoc = globalThis.document;
  globalThis.document = { getElementById: (id) => mounts[id] || null };
  const origSI = globalThis.setInterval; const origCI = globalThis.clearInterval;
  let interval = null;
  globalThis.setInterval = (fn, ms) => { interval = ms; return 1; };
  globalThis.clearInterval = () => {};
  const f = async (u) => {
    urls.push(u);
    if (u.endsWith('/events')) return { ok: true, json: async () => ({ events: [] }) };
    if (!u.includes('/log')) return { ok: true, json: async () => mk(2) };
    return { ok: true, text: async () => 'agent line 1\n' };
  };
  try {
    await runLogEventsUpdate({ dispatch: { run_id: 'r1' } }, f);
    await pollTail(f);
    assert.equal(interval, 3000);
    assert.ok(urls.some((u) => u.startsWith('/api/sprints/dispatch/r1/log?')));
    assert.equal(body.textContent, 'agent line 1\n');
  } finally {
    runLogEventsStop();
    globalThis.document = origDoc; globalThis.setInterval = origSI; globalThis.clearInterval = origCI;
  }
});
