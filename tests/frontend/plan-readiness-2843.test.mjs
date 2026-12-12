import test from 'node:test';
import assert from 'node:assert/strict';
import { planNotReadyHtml, planIsNotReady } from '../../apps/dashboard/static/src/sprint-board/plan-not-ready.js';
import { planReadinessSentence, planEstimateText } from '../../apps/dashboard/static/src/sprint-board/plan-readiness.js';

const chk = (key, ok, count, text, action) => ({ key, ok, count, text, action: ok ? null : action });
const RD = {
  ready: false, estimate_hours: 4.5, budget_hours: 3, estimate_minutes: 270, budget_minutes: 180,
  checks: [
    chk('missing-ac', false, 13, '13 tickets missing AC', { type: 'draft_ac', label: 'Draft AC with BA' }),
    chk('unestimated', true, 0, 'All tickets estimated'),
    chk('collisions', true, 0, 'No branch collisions'),
    chk('budget', false, 270, 'Over budget (1.5h over 3h)', { type: 'move_tickets', label: 'Move tickets' }),
  ],
};
const PF = { ok: true, warnings: { missing_ac: [], unestimated: [] }, dag: { tickets: [] }, sprint_readiness: RD };
const html = (pf) => planNotReadyHtml('sprint-166', { display: 'Sprint 166', pf, busy: false, error: null });

test('ac1: not-ready names both reasons and Run disabled', () => {
  const h = html(PF);
  assert.equal(planIsNotReady(PF), true);
  assert.match(h, /13 tickets missing AC/);
  assert.match(h, /Over budget/);
  assert.match(h, /data-action="run" disabled/);
});

test('ac2: "ready to run" never appears while a check fails', () => {
  const s = planReadinessSentence('Sprint 166', RD);
  assert.match(s, /not ready: add AC to 13 tickets, trim/);
  assert.doesNotMatch(s, /ready to run/i);
  assert.doesNotMatch(html(PF), /ready to run/i);
  assert.match(planReadinessSentence('Sprint 1', { ...RD, ready: true, checks: [] }), /ready to run/);
});

test('ac3: card shows estimate versus budget', () => {
  assert.equal(planEstimateText(RD), 'about 4.5h of 3h estimate');
  assert.match(html(PF), /about 4\.5h of 3h estimate/);
});

test('ac4: failing check rows render action buttons, passing rows do not', () => {
  const h = html(PF);
  assert.match(h, /Draft AC with BA/);
  assert.match(h, /Move tickets/);
  assert.equal((h.match(/data-check-action=/g) || []).length, 2);
});
