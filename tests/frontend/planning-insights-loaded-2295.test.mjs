import test from 'node:test';
import assert from 'node:assert/strict';

const slot = { dataset: {}, innerHTML: '' };
let calls = 0;
globalThis.document = { getElementById: (id) => (id === 'pi-stale-sprint-1' ? slot : null) };
globalThis.escHtml = (s) => String(s);
globalThis._smgmtRepo = () => 'o/r';
globalThis._smgmtRunningLabels = new Set();
globalThis._smgmtFinishedLabels = new Set();
const mod = await import('../../apps/dashboard/static/src/sprint-board/planning-insights.js');

test('AC: failing /preflight (!ok) is fetched once, not on every render', async () => {
  globalThis.fetch = async () => { calls++; return { ok: false, json: async () => ({}) }; };
  await mod._smgmtLoadPlanningInsights(['sprint-1']);
  await mod._smgmtLoadPlanningInsights(['sprint-1']);
  await mod._smgmtLoadPlanningInsights(['sprint-1']);
  assert.equal(calls, 1);
  assert.equal(slot.dataset.loaded, '1');
});

test('AC: successful load still renders and is not refetched', async () => {
  calls = 0; slot.dataset = {}; slot.innerHTML = '';
  globalThis.fetch = async () => { calls++; return { ok: true, json: async () => ({ warnings: { unestimated: [4] } }) }; };
  await mod._smgmtLoadPlanningInsights(['sprint-1']);
  await mod._smgmtLoadPlanningInsights(['sprint-1']);
  assert.equal(calls, 1);
  assert.match(slot.innerHTML, /1 not estimated:/);
});
