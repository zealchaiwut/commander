// Behavioral tests for issue #2498 (Plan not-ready sprint + readiness checklist).
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  planReadinessItems, planIsNotReady, planTicketRows, planNotReadyHtml, planFixReadiness,
} from '../../apps/dashboard/static/src/sprint-board/plan-not-ready.js';

const NOT_READY = {
  ok: true, cycle: null,
  warnings: { missing_ac: ['#11'], unestimated: ['#11', '#12'], stale_estimates: [] },
  dag: { tickets: [
    { id: '#11', number: 11, title: 'Alpha thing', size: null },
    { id: '#12', number: 12, title: 'Beta <b>thing</b>', size: 'size-M' },
    { id: '#13', number: 13, title: 'Gamma', size: 'size-S' },
  ] },
};
const READY = { ok: true, cycle: null, warnings: { missing_ac: [], unestimated: [], stale_estimates: [] },
  dag: { tickets: [{ id: '#13', number: 13, title: 'Gamma', size: 'size-S' }] } };

const html = (pf, extra = {}) => planNotReadyHtml('sprint-7', { display: 'Sprint 7', pf, busy: false, error: null, ...extra });
const count = (s, re) => (s.match(re) || []).length;

test('not-ready payload is detected; ready is not', () => {
  assert.equal(planIsNotReady(NOT_READY), true);
  assert.equal(planIsNotReady(READY), false);
  assert.equal(planIsNotReady({ ...READY, ok: false }), true);
});

test('block carries data-ref and is expanded', () => {
  const h = html(NOT_READY);
  assert.match(h, /data-ref="plan\.sprint-not-ready"/);
  assert.match(h, /data-expanded="true"/);
  assert.match(h, /data-ref="plan\.readiness-checklist"/);
});

test('checklist: exactly four items in fixed order, values from payload', () => {
  const items = planReadinessItems(NOT_READY);
  assert.deepEqual(items.map((i) => i.key), ['missing-ac', 'unestimated', 'collisions', 'budget']);
  assert.equal(items[0].count, 1); assert.equal(items[0].ok, false);
  assert.equal(items[1].count, 2); assert.equal(items[1].ok, false);
  assert.equal(items[2].ok, true);
  const h = html(NOT_READY);
  assert.equal(count(h, /class="plan-check /g), 4);
  assert.match(h, /1 ticket missing AC/);
  assert.match(h, /2 tickets not estimated/);
  const cyc = planReadinessItems({ ...READY, cycle: ['#1', '#2'] });
  assert.equal(cyc[2].ok, false); assert.equal(cyc[2].count, 2);
});

test('pass and fail are distinguishable by text/icon, not colour alone', () => {
  const h = html(NOT_READY);
  assert.match(h, /data-status="fail"[\s\S]*?✕[\s\S]*?Fail: /);
  assert.match(h, /data-status="pass"[\s\S]*?✓[\s\S]*?Pass: /);
});

test('budget item uses supplied cap and size minutes', () => {
  const items = planReadinessItems(NOT_READY, { budgetMinutes: 10, sizeMinutes: () => 8 });
  assert.equal(items[3].ok, false); assert.equal(items[3].count, 16);
});

test('Fix readiness is sole primary; Run disabled and not clickable', () => {
  const h = html(NOT_READY);
  assert.equal(count(h, /plan-row-btn--pri/g), 1);
  assert.match(h, /plan-row-btn plan-row-btn--pri" data-action="fix-readiness"/);
  assert.match(h, /<button[^>]*data-action="run" disabled aria-disabled="true"/);
  assert.match(h, /Fix readiness/);
});

test('ready: Run enabled primary, Fix readiness not primary', () => {
  const h = html(READY);
  assert.match(h, /plan-row-btn plan-row-btn--pri" data-action="run"/);
  assert.doesNotMatch(h, /data-action="run" disabled/);
  assert.doesNotMatch(h, /plan-row-btn--pri" data-action="fix-readiness"/);
});

test('busy disables Fix readiness', () => {
  assert.match(html(NOT_READY, { busy: true }), /data-action="fix-readiness"[^>]*disabled/);
});

test('one ticket row per ticket with real number/title, AC chip, size chip or unestimated', () => {
  const rows = planTicketRows(NOT_READY);
  assert.equal(rows.length, 3);
  assert.deepEqual(rows.map((r) => r.hasAc), [false, true, true]);
  const h = html(NOT_READY);
  assert.equal(count(h, /class="plan-ticket-row"/g), 3);
  assert.match(h, /#11/); assert.match(h, /Alpha thing/);
  assert.match(h, /no AC/); assert.match(h, /not estimated<\/span>/);
  assert.match(h, /size-M/);
  assert.doesNotMatch(h, /<b>thing<\/b>/); // escaped
});

function mkFetch(responses) {
  const calls = [];
  const f = async (url, opts = {}) => {
    calls.push({ url, method: opts.method || 'GET' });
    const r = responses.shift();
    return { ok: r.ok, status: r.status || (r.ok ? 200 : 500), text: async () => '', json: async () => r.body };
  };
  return { f, calls };
}

test('fix success: one POST, then re-fetch preflight and update state', async () => {
  const { f, calls } = mkFetch([{ ok: true }, { ok: true, body: READY }]);
  const renders = []; const state = { busy: false, error: null, pf: NOT_READY };
  await planFixReadiness({ label: 'sprint-7', repo: 'o/r', state, fetch: f, render: () => renders.push(state.busy) });
  assert.equal(calls.filter((c) => c.method === 'POST').length, 1);
  assert.match(calls[0].url, /\/api\/sprints\/sprint-7\/preflight-fix/);
  assert.match(calls[1].url, /\/api\/sprints\/sprint-7\/preflight\?/);
  assert.equal(calls[1].method, 'GET');
  assert.deepEqual(renders, [true, false]); // disabled while in flight
  assert.equal(state.pf, READY);
  assert.equal(planIsNotReady(state.pf), false);
});

test('fix error: inline error, button re-enabled, Run stays disabled, no refetch', async () => {
  const { f, calls } = mkFetch([{ ok: false, status: 502 }]);
  const state = { busy: false, error: null, pf: NOT_READY };
  await planFixReadiness({ label: 'sprint-7', repo: 'o/r', state, fetch: f, render: () => {} });
  assert.equal(calls.length, 1);
  assert.equal(state.busy, false);
  assert.match(state.error, /502/);
  const h = html(state.pf, { error: state.error });
  assert.match(h, /role="alert"/);
  assert.match(h, /data-action="run" disabled/);
  assert.doesNotMatch(h, /data-action="fix-readiness"[^>]*disabled/);
});

test('double submit while busy sends nothing', async () => {
  const { f, calls } = mkFetch([]);
  await planFixReadiness({ label: 's', repo: 'o/r', state: { busy: true }, fetch: f, render: () => {} });
  assert.equal(calls.length, 0);
});
