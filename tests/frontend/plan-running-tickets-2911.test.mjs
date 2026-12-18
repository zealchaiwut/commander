// Behavioral tests for issue #2911 (Plan tab: running sprint shows its tickets).
import test from 'node:test';
import assert from 'node:assert/strict';
import { planSprintRowHtml } from '../../apps/dashboard/static/src/sprint-board/plan-rows.js';
import { planRunTicketsFill, planRunTicketsHtml, runTicketsHtml } from '../../apps/dashboard/static/src/run/run-tickets.js';

const run = {
  sprint_label: 'sprint-9', run_id: 'r9', status: 'running', current_issue: 2, current_step: 'tester',
  ticket_statuses: [{ issue: 1, status: 'done' }, { issue: 2, status: 'running' }, { issue: 3, status: 'queued' }],
  ticket_titles: { 1: 'One', 2: 'Two', 3: 'Three' }, ticket_sizes: {},
  outcomes: [{ issue: 1, step: 'coder', ok: true, duration_s: 5 }, { issue: 1, step: 'tester', ok: true, duration_s: 3 },
    { issue: 2, step: 'coder', ok: true, duration_s: 4 }],
};

test('running row with dispatch run_id carries a ticket mount', () => {
  const html = planSprintRowHtml('sprint-9', { state: 'running', display: 'Sprint 9', ticketCount: 3,
    live: { done_count: 1, total_count: 3, dispatch: { run_id: 'r9' } }, canDelete: false });
  assert.match(html, /data-ref="plan\.running-tickets"[^>]*data-run-id="r9"/);
  assert.match(html, /data-ref="plan\.sprint-row-running"/);
});

test('non-running rows have no ticket mount', () => {
  for (const state of ['ready', 'done']) {
    const html = planSprintRowHtml('s', { state, display: 'S', ticketCount: 1,
      live: { dispatch: { run_id: 'r9' } }, canDelete: false });
    assert.doesNotMatch(html, /plan\.running-tickets/);
  }
});

test('Plan ticket list is the Run component output with step chips and current highlight', () => {
  const html = planRunTicketsHtml(run);
  // #2930: Plan uses the compact variant of the same Run rows (no filters, no timeline).
  assert.match(html, /data-variant="compact"/);
  assert.equal((html.match(/run-tk-compact\b/g) || []).length >= 3, true);
  assert.ok(runTicketsHtml(run, { filter: 'all' }).includes('data-ref="run.current-row"'));
  assert.equal((html.match(/run-tk-row/g) || []).length >= 3, true);
  assert.match(html, /data-ref="run\.current-row"/);
  assert.match(html, /coder/); assert.match(html, /tester/);
  assert.ok(html.includes('Two'));
});

test('fill fetches the dispatch snapshot and paints the mount', async () => {
  const urls = [];
  const mount = { dataset: { runId: 'r9' }, innerHTML: '', isConnected: true };
  const root = { querySelectorAll: () => [mount] };
  await planRunTicketsFill(root, async (u) => { urls.push(u); return { ok: true, json: async () => run }; });
  assert.deepEqual(urls, ['/api/sprints/dispatch/r9']);
  assert.match(mount.innerHTML, /run-tk-current/);
});

test('fill keeps cached paint when fetch fails', async () => {
  const mount = { dataset: { runId: 'r9' }, innerHTML: '', isConnected: true };
  await planRunTicketsFill({ querySelectorAll: () => [mount] }, async () => { throw new Error('x'); });
  assert.match(mount.innerHTML, /run-tk-row/);
});
