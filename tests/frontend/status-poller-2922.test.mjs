import test from 'node:test';
import assert from 'node:assert/strict';
import { createStatusPoller, createLimitedFetch, STATUS_POLL_MS } from '../../apps/dashboard/static/src/shell/status-poller.js';

function harness(extra = {}) {
  const urls = [];
  let inflight = 0, peak = 0;
  const fetchFn = async (u) => {
    urls.push(u); inflight++; peak = Math.max(peak, inflight);
    await new Promise(r => setImmediate(r));
    inflight--;
    return { ok: true, json: async () => ({ projects: [], ...extra }) };
  };
  const doc = { visibilityState: 'visible', _l: {},
    addEventListener(e, f) { this._l[e] = f; }, removeEventListener() {} };
  let tick = null;
  const p = createStatusPoller({ fetchFn, doc,
    setIntervalFn: (f, ms) => { tick = { f, ms }; return 1; }, clearIntervalFn: () => { tick = null; } });
  return { p, urls, doc, getTick: () => tick, peak: () => peak };
}
const flush = () => new Promise(r => setTimeout(r, 5));

test('AC1/3: one /api/status poll at 10s, no legacy endpoints', async () => {
  const h = harness(); h.p.start(); await flush();
  assert.equal(h.getTick().ms, 10000); assert.equal(STATUS_POLL_MS, 10000);
  for (let i = 0; i < 6; i++) { h.getTick().f(); await flush(); }
  assert.equal(h.urls.length, 7);
  assert.ok(h.urls.every(u => u.startsWith('/api/status')));
  assert.ok(!h.urls.some(u => /running|sprint-nav-status|sprint-status|timeline|dispatch/.test(u)));
});

test('AC2: subscribers read shared data without fetching', async () => {
  const h = harness({ marker: 7 }); const got = [];
  h.p.subscribe(s => got.push(s.marker)); h.p.subscribe(s => got.push(s.marker));
  h.p.start(); await flush();
  assert.deepEqual(got, [7, 7]); assert.equal(h.urls.length, 1);
});

test('AC4: never more than 3 in flight', async () => {
  let inflight = 0, peak = 0;
  const lf = createLimitedFetch(async () => { inflight++; peak = Math.max(peak, inflight); await new Promise(r => setImmediate(r)); inflight--; return {}; });
  await Promise.all(Array.from({ length: 20 }, (_, i) => lf('/x' + i)));
  assert.equal(peak, 3);
});

test('AC5: pauses when hidden, immediate refresh on visible', async () => {
  const h = harness(); h.p.start(); await flush();
  h.doc.visibilityState = 'hidden'; h.doc._l.visibilitychange();
  assert.equal(h.getTick(), null);
  h.p._isRunning && assert.equal(h.p._isRunning(), false);
  await flush(); assert.equal(h.urls.length, 1);
  h.doc.visibilityState = 'visible'; h.doc._l.visibilitychange(); await flush();
  assert.equal(h.urls.length, 2); assert.equal(h.getTick().ms, 10000);
});

test('AC6: first 10s load with running sprints <= 8 requests', async () => {
  const h = harness({ projects: [{ project: 'a', running: { run_id: 'r1', status: 'running' } }, { project: 'b', running: { run_id: 'r2', status: 'running' } }] });
  h.p.start(); await flush();
  await Promise.all(['r1', 'r2', 'r1', 'r2'].map(r => h.p.dispatchRunCached(r)));
  await h.p.dispatchRunCached('r1'); // cached, same version
  assert.ok(h.urls.length <= 8, h.urls.join());
  assert.equal(h.urls.filter(u => u.includes('dispatch')).length, 2);
  assert.ok(h.peak() <= 3);
});
