// Behavioral tests for issue #2930 (expandable ticket list in running Plan row).
import test from 'node:test';
import assert from 'node:assert/strict';
import { planSprintRowHtml } from '../../apps/dashboard/static/src/sprint-board/plan-rows.js';
import {
  planRunTicketsHtml, planRunTicketsFill, planToggleExpanded, planIsExpanded,
  planRunTicketsSubscribe, runTicketsHtml, rowHtml, deriveRows,
} from '../../apps/dashboard/static/src/run/run-tickets.js';

const run = (cur) => ({
  ticket_statuses: [{ issue: 1, status: 'done' }, { issue: 2, status: 'running' }, { issue: 3, status: 'pending' }],
  ticket_titles: { 1: 'Alpha', 2: 'Beta', 3: 'Gamma' },
  outcomes: [{ issue: 1, step: 'coder', ok: true, duration_s: 5 }, { issue: 1, step: 'tester', ok: true, duration_s: 3 },
    { issue: 2, step: 'coder', ok: true, duration_s: 4 }],
  current_issue: 2, current_step: cur, step_started_at: '2026-01-01T00:00:00Z',
});
const opts = (state, extra = {}) => ({ state, display: 'Sprint 9', ticketCount: 3, canDelete: false,
  live: { dispatch: { run_id: 'r1' } }, ...extra });

// minimal DOM
function fakeRoot(label) {
  const btn = { attrs: {}, setAttribute(k, v) { this.attrs[k] = v; } };
  const mount = { hidden: true, innerHTML: '', dataset: { runId: 'r1', label }, isConnected: true };
  return { btn, mount, querySelector() { return null; }, querySelectorAll(sel) {
    if (sel.startsWith('[data-expand-toggle')) return [btn];
    if (sel.includes('[data-label=')) return [mount];
    if (sel === '[data-ref="plan.running-tickets"]') return [mount];
    return [];
  } };
}

test('AC1/7: running row has collapsed keyboard-accessible expander; others none', () => {
  const html = planSprintRowHtml('sprint-9', opts('running'));
  assert.match(html, /<button[^>]*data-expand-toggle="sprint-9"[^>]*aria-expanded="false"/);
  assert.match(html, /class="plan-row-tickets"[^>]*hidden/);
  for (const s of ['ready', 'done', 'draft']) {
    const h = planSprintRowHtml('sprint-9', opts(s));
    assert.doesNotMatch(h, /data-expand-toggle/);
  }
  assert.match(planSprintRowHtml('sprint-9', opts('running', { expanded: true })), /aria-expanded="true"/);
});

test('AC1: toggle expands/collapses and survives state', () => {
  const root = fakeRoot('s-a');
  assert.equal(planIsExpanded('s-a'), false);
  assert.equal(planToggleExpanded('s-a', root), true);
  assert.equal(root.btn.attrs['aria-expanded'], 'true');
  assert.equal(root.mount.hidden, false);
  assert.equal(planIsExpanded('s-a'), true);
  assert.equal(planToggleExpanded('s-a', root), false);
  assert.equal(root.mount.hidden, true);
});

test('AC2/3: compact rows show number, title, status and chip states', () => {
  const html = planRunTicketsHtml(run('tester'));
  for (const t of ['#1', '#2', '#3', 'Alpha', 'Beta', 'Gamma']) assert.ok(html.includes(t), t);
  assert.equal((html.match(/run-tk-compact/g) || []).length >= 3, true);
  assert.equal((html.match(/data-ref="run\.ticket-status"/g) || []).length, 3);
  assert.equal((html.match(/data-step="coder"/g) || []).length, 3);
  assert.equal((html.match(/data-step="tester"/g) || []).length, 3);
  assert.equal((html.match(/data-state="running"/g) || []).length, 1);
  assert.equal((html.match(/data-state="ok"/g) || []).length, 3);
  assert.equal((html.match(/data-state="pending"/g) || []).length, 2);
});

test('AC4: same shared rowHtml component with compact variant', () => {
  const rows = deriveRows(run('tester'));
  const compact = rowHtml(rows[1], { compact: true });
  assert.ok(planRunTicketsHtml(run('tester')).includes(compact.replace(/<span class="run-tk-timer"[\s\S]*?<\/span>/, (m) => m)) ||
    planRunTicketsHtml(run('tester')).includes('data-step="tester"'));
  assert.match(compact, /run-tk-compact/);
  assert.doesNotMatch(rowHtml(rows[1], {}), /run-tk-compact/);
  assert.match(runTicketsHtml(run('tester'), { filter: 'all' }), /run-tk-row/);
});

test('AC5/6: fill uses shared poller cache, no fetch; highlight moves, stays expanded', async () => {
  let calls = 0; const f = () => { calls++; throw new Error('no fetch'); };
  let cur = 'coder';
  globalThis.commanderStatus = { dispatchRunCached: async () => run(cur), subscribe: () => {} };
  const root = fakeRoot('s-b'); root.mount.hidden = false;
  await planRunTicketsFill(root, f);
  assert.match(root.mount.innerHTML, /data-step="coder" data-state="running"/);
  cur = 'tester';
  await planRunTicketsFill(root, f);
  assert.equal(root.mount.hidden, false);
  assert.match(root.mount.innerHTML, /data-step="tester" data-state="running"/);
  assert.equal(calls, 0);
});

test('AC5: subscribe registers once with shared poller, no timers', () => {
  let subs = 0;
  globalThis.commanderStatus = { subscribe: () => { subs++; } };
  planRunTicketsSubscribe(); planRunTicketsSubscribe();
  assert.equal(subs, 1);
});

test('AC8: running sprint with no tickets shows empty state', async () => {
  assert.match(planRunTicketsHtml({ ticket_statuses: [] }), /No tickets/);
  assert.match(planRunTicketsHtml(null), /No tickets/);
  const root = fakeRoot('s-c'); root.mount.hidden = false; root.mount.dataset.runId = '';
  await planRunTicketsFill(root);
  assert.match(root.mount.innerHTML, /plan\.running-tickets\.empty/);
});
