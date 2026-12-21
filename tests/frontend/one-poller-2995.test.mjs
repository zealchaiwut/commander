// Issue #2995 — Run-tab visibility gate + one-poller behaviour (fetch spy, no live HTTP).
import test from 'node:test';
import assert from 'node:assert/strict';

const intervals = [];
const realSI = globalThis.setInterval, realCI = globalThis.clearInterval;
globalThis.setInterval = (fn, ms) => { intervals.push({ fn, ms }); return intervals.length; };
globalThis.clearInterval = () => {};
const fakeEl = () => ({ innerHTML: '', textContent: '', style: {}, dataset: {}, classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
  addEventListener() {}, removeEventListener() {}, querySelector: () => null, querySelectorAll: () => [], appendChild() {}, setAttribute() {}, getAttribute: () => null });
globalThis.document = { visibilityState: 'visible', hidden: false, addEventListener() {}, removeEventListener() {},
  getElementById: () => null, querySelector: () => null, querySelectorAll: () => [], createElement: fakeEl };

const vis = await import('../../apps/dashboard/static/src/run/run-visibility.js');
const logs = await import('../../apps/dashboard/static/src/run/run-log-events.js');
const hdr = await import('../../apps/dashboard/static/src/run/run-header.js');
const tix = await import('../../apps/dashboard/static/src/run/run-tickets.js');
const { createStatusPoller } = await import('../../apps/dashboard/static/src/shell/status-poller.js');

const LIVE = { dispatch: { run_id: 'r1' } };
const spy = () => { const urls = []; const f = async (u) => { urls.push(String(u)); return { ok: true, json: async () => ({ events: [], tickets: [], status: 'running' }), text: async () => '' }; }; f.urls = urls; return f; };

test('AC1: no run/timeline/events/log fetches while Run tab hidden', async () => {
  vis._resetRunVisible(); vis.setRunVisible(false);
  const f = spy();
  await hdr.runHeaderUpdate(LIVE, f);
  await tix.runTicketsUpdate(LIVE, f);
  await logs.runLogEventsUpdate(LIVE, f);
  await logs.pollTail(f);
  assert.deepEqual(f.urls, []);
});

test('AC1: document hidden also blocks run fetches even if Run tab selected', async () => {
  vis._resetRunVisible(); vis.setRunVisible(true);
  globalThis.document.visibilityState = 'hidden';
  const f = spy();
  await hdr.runHeaderUpdate(LIVE, f);
  await tix.runTicketsUpdate(LIVE, f);
  await logs.runLogEventsUpdate(LIVE, f);
  assert.deepEqual(f.urls, []);
  globalThis.document.visibilityState = 'visible';
});

test('AC1: run fetches start once Run tab becomes visible', async () => {
  vis._resetRunVisible(); vis.setRunVisible(true);
  const f = spy();
  await hdr.runHeaderUpdate(LIVE, f);
  await logs.runLogEventsUpdate(LIVE, f);
  assert.ok(f.urls.some(u => u.includes('/api/sprints/dispatch/r1')), JSON.stringify(f.urls));
});

test('AC1: hiding Run tab notifies listeners (stop polling)', () => {
  vis._resetRunVisible();
  const seen = []; vis.onRunVisibleChange(v => seen.push(v));
  vis.setRunVisible(true); vis.setRunVisible(false); vis.setRunVisible(false);
  assert.deepEqual(seen, [true, false]);
});

test('AC1/4: only the shared poller registers a recurring snapshot interval; hidden Run registers none', async () => {
  vis._resetRunVisible(); vis.setRunVisible(false);
  intervals.length = 0;
  const f = spy();
  await hdr.runHeaderUpdate(LIVE, f); await tix.runTicketsUpdate(LIVE, f); await logs.runLogEventsUpdate(LIVE, f);
  assert.equal(intervals.length, 0, 'run modules must not register intervals while hidden');
  const urls = [];
  const p = createStatusPoller({ fetchFn: async (u) => { urls.push(u); return { ok: true, json: async () => ({ projects: [] }) }; },
    doc: { visibilityState: 'visible', addEventListener() {}, removeEventListener() {} },
    setIntervalFn: (fn, ms) => { intervals.push({ fn, ms, poller: true }); return 1; } });
  p.start(); await new Promise(r => setTimeout(r, 5));
  const pollers = intervals.filter(i => i.poller);
  assert.equal(pollers.length, 1); assert.equal(pollers[0].ms, 10000);
  assert.equal(intervals.length, 1);
  assert.ok(urls.every(u => u.startsWith('/api/status')));
});

test('AC2: History open with running sprint: <=8 API calls in 20s (shared poll, fake ticks)', async () => {
  vis._resetRunVisible(); vis.setRunVisible(false); // History, not Run
  const urls = []; let tick;
  const fetchFn = async (u) => { urls.push(u); return { ok: true, json: async () => ({ projects: [{ running: { run_id: 'r1', status: 'running' } }] }) }; };
  const p = createStatusPoller({ fetchFn, doc: { visibilityState: 'visible', addEventListener() {}, removeEventListener() {} },
    setIntervalFn: (fn) => { tick = fn; return 1; } });
  p.start(); await new Promise(r => setTimeout(r, 5));
  // 20s => 2 ticks of 10s; run modules also fire on each snapshot but are gated
  const f = spy();
  for (let i = 0; i < 2; i++) { tick(); await new Promise(r => setTimeout(r, 5));
    await hdr.runHeaderUpdate(LIVE, f); await tix.runTicketsUpdate(LIVE, f); await logs.runLogEventsUpdate(LIVE, f); }
  // history first page + counts (2 calls) + poller
  const historyCalls = 2;
  assert.ok(urls.length + f.urls.length + historyCalls <= 8, `${urls.length} + ${f.urls.length}`);
  assert.equal(f.urls.length, 0);
});
