// Behavioral tests for issue #2973 (tickets in Plan running sprint row).
import test from 'node:test';
import assert from 'node:assert/strict';
import { planSprintRowHtml } from '../../apps/dashboard/static/src/sprint-board/plan-rows.js';
import { planRunTicketsHtml, planToggleExpanded, rowHtml, deriveRows, runTicketsHtml } from '../../apps/dashboard/static/src/run/run-tickets.js';

const run = (cur) => ({
  ticket_statuses: [{ issue: 1, status: 'done' }, { issue: 2, status: 'running' }, { issue: 3, status: 'pending' }],
  ticket_titles: { 1: 'Alpha', 2: 'Beta', 3: 'Gamma' },
  outcomes: [{ issue: 1, step: 'coder', ok: true, duration_s: 5 }, { issue: 1, step: 'tester', ok: true, duration_s: 3 },
    { issue: 2, step: 'coder', ok: true, duration_s: 4 }],
  current_issue: 2, current_step: cur, step_started_at: '2026-01-01T00:00:00Z',
});
const opts = (state, extra = {}) => ({ state, display: 'Sprint 9', ticketCount: 3, canDelete: false,
  live: { dispatch: { run_id: 'r1' } }, ...extra });

test('AC1/6/7: collapsed by default, aria-expanded button, running only', () => {
  const h = planSprintRowHtml('sprint-9', opts('running'));
  assert.match(h, /<button[^>]*data-expand-toggle="sprint-9"[^>]*aria-expanded="false"/);
  assert.match(h, /class="plan-row-tickets"[^>]*hidden/);
  assert.doesNotMatch(planSprintRowHtml('sprint-9', opts('ready')), /data-expand-toggle/);
});

test('AC6: toggle flips aria-expanded and hides list', () => {
  const btn = { attrs: {}, setAttribute(k, v) { this.attrs[k] = v; } };
  const mount = { hidden: true, innerHTML: '', dataset: {}, isConnected: true };
  const root = { querySelector() { return null; }, querySelectorAll(sel) {
    if (sel.startsWith('[data-expand-toggle')) return [btn];
    if (sel.includes('[data-label=')) return [mount];
    return []; } };
  assert.equal(planToggleExpanded('s-2973', root), true);
  assert.equal(btn.attrs['aria-expanded'], 'true'); assert.equal(mount.hidden, false);
  assert.equal(planToggleExpanded('s-2973', root), false);
  assert.equal(btn.attrs['aria-expanded'], 'false'); assert.equal(mount.hidden, true);
});

test('AC2/3/4: one row per ticket with coder+tester chips; only current highlighted', () => {
  const html = planRunTicketsHtml(run('tester'));
  assert.equal((html.match(/class="row run-tk-row/g) || []).length, 3);
  assert.equal((html.match(/data-step="coder"/g) || []).length, 3);
  assert.equal((html.match(/data-step="tester"/g) || []).length, 3);
  assert.equal((html.match(/data-state="running"/g) || []).length, 1);
  assert.match(html, /data-state="running"[^>]*data-step="tester"|data-step="tester"[^>]*data-state="running"/);
});

test('AC5: shared rowHtml; Run page rows not compact', () => {
  const rows = deriveRows(run('coder'));
  assert.match(rowHtml(rows[1], { compact: true }), /run-tk-compact/);
  assert.doesNotMatch(rowHtml(rows[1], {}), /run-tk-compact/);
  assert.doesNotMatch(runTicketsHtml(run('coder'), { filter: 'all' }), /data-variant="compact"/);
});

test('AC8: zero tickets shows empty state', () => {
  assert.match(planRunTicketsHtml({ ticket_statuses: [], outcomes: [] }), /plan\.running-tickets\.empty/);
  assert.match(planRunTicketsHtml(null), /No tickets/);
});
