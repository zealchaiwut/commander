// Issue #2927: Run view first-paint skeleton behaviour (behavioural, no live HTTP).
import test from 'node:test';
import assert from 'node:assert/strict';

const mounts = {};
const mk = (id) => (mounts[id] = { id, innerHTML: '', querySelector: () => null });
mk('run-header-mount'); mk('run-tickets-mount');
globalThis.document = { getElementById: (id) => mounts[id] || null, addEventListener() {} };

let latest = null, err = false;
const fetchSpy = [];
globalThis.fetch = async (u) => { fetchSpy.push(u); throw new Error('no live http'); };
const RUN = { run_id: 'r1', status: 'running', sprint_label: 'sprint-1', tickets: [], steps: [] };
let dispatchCalls = 0;
globalThis.commanderStatus = {
  getLatest: () => latest, getError: () => err,
  dispatchRunCached: async () => { dispatchCalls++; return RUN; },
};

const hdr = await import('../../apps/dashboard/static/src/run/run-header.js');
const tk = await import('../../apps/dashboard/static/src/run/run-tickets.js');
const fp = await import('../../apps/dashboard/static/src/run/run-first-paint.js');
const both = (live) => Promise.all([hdr.runHeaderUpdate(live), tk.runTicketsUpdate(live)]);
const H = () => mounts['run-header-mount'].innerHTML, T = () => mounts['run-tickets-mount'].innerHTML;

test('loading: skeleton in header and tickets, never "No active run"', async () => {
  latest = null; err = false;
  await both({ dispatch: null });
  assert.match(H(), /run\.header\.skeleton/);
  assert.match(T(), /run\.tickets\.skeleton/);
  assert.ok(!H().includes('No active run') && !T().includes('No active run'));
  assert.equal(fetchSpy.length, 0);
});

test('loaded with a run: header and tickets both populated in same state', async () => {
  latest = { dispatch: { run_id: 'r1' } };
  await both({ dispatch: { run_id: 'r1' } });
  assert.ok(!H().includes('skeleton') && !T().includes('skeleton'));
  assert.match(H(), /Running/);
  assert.match(H(), /data-ref="run.header"/);
  assert.match(T(), /data-ref="run.tickets"/);
  assert.equal(fetchSpy.length, 0, 'no own fetch');
});

test('loaded with no run: "No active run" shown', async () => {
  latest = { dispatch: null };
  await both({ dispatch: null });
  assert.match(H(), /No active run/);
  assert.ok(!H().includes('skeleton'));
});

test('fetch failure before first snapshot: error/retry, not "No active run"', async () => {
  latest = null; err = true;
  await both({ dispatch: null });
  assert.match(H(), /run-retry-load/);
  assert.ok(!H().includes('No active run'));
  assert.ok(!T().includes('No active run'));
});

test('skeleton heights match loaded min-heights', () => {
  assert.equal(fp.runLoadState({ getLatest: () => null }), 'loading');
  assert.match(fp.runHeaderSkeletonHtml(), /min-height:112px/);
});
