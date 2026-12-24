import test from 'node:test';
import assert from 'node:assert/strict';

const slot = { dataset: {}, innerHTML: '' };
const urls = [];
globalThis.document = { getElementById: (id) => (id === 'pi-stale-sprint-1' ? slot : null) };
globalThis.escHtml = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
globalThis._smgmtRepo = () => 'o/r';
globalThis._smgmtRunningLabels = new Set();
globalThis._smgmtFinishedLabels = new Set();

const mod = await import('../../apps/dashboard/static/src/sprint-board/planning-insights.js');

function mockFetch(warnings) {
  globalThis.fetch = async (u) => { urls.push(u); return { ok: true, json: async () => ({ warnings }) }; };
  slot.dataset = {}; slot.innerHTML = '';
}

test('AC: unestimated and missing_ac render inline', async () => {
  mockFetch({ stale_estimates: [], unestimated: [11, 12], missing_ac: [13] });
  await mod._smgmtLoadPlanningInsights(['sprint-1']);
  assert.match(urls.at(-1), /preflight/);
  assert.match(slot.innerHTML, /2 not estimated:/);
  assert.match(slot.innerHTML, /11, 12/);
  assert.match(slot.innerHTML, /1 missing acceptance criteria:/);
  assert.match(slot.innerHTML, /13/);
});

test('AC: stale estimates still render alongside', async () => {
  mockFetch({ stale_estimates: [5], unestimated: [1], missing_ac: [] });
  await mod._smgmtLoadPlanningInsights(['sprint-1']);
  assert.match(slot.innerHTML, /1 stale estimate:/);
  assert.match(slot.innerHTML, /1 not estimated:/);
  assert.doesNotMatch(slot.innerHTML, /missing acceptance/);
});

test('AC: no warnings renders nothing; missing keys tolerated', async () => {
  mockFetch({});
  await mod._smgmtLoadPlanningInsights(['sprint-1']);
  assert.equal(slot.innerHTML, '');
  assert.equal(mod._smgmtReadinessWarningHtml(undefined, 'x', 't'), '');
  assert.equal(mod._smgmtReadinessWarningHtml([], 'x', 't'), '');
});
