import test from 'node:test';
import assert from 'node:assert/strict';
if (typeof globalThis.window === 'undefined') globalThis.window = globalThis;
globalThis.document = { getElementById: () => null, querySelector: () => null };
const noop = () => {};
Object.assign(globalThis, {
  escHtml: (s) => String(s), sprintLabelDisplay: (s) => String(s),
  _slug: 'p', _cachedFullRepo: { p: 'o/p' }, _smgmtAnySprintRunning: false,
  _smgmtBySprint: {}, _smgmtUpdateSubnav: noop, _nextSprintSublabel: (l) => l,
  finishSprintAndWait: noop, bulkCompleteLineageAndWait: noop, _smgmtBoardLock: noop,
  _smgmtBoardProgress: noop, _smgmtBoardLog: noop, _smgmtBoardFinish: noop,
  loadSprintMgmt: noop, CSS: { escape: (s) => s }, requestAnimationFrame: noop,
});
const { _histLoadLedger, _histResetLedgerCache } =
  await import('../../apps/dashboard/static/src/sprint-board/history.js');
const ledger = () => { const el = { innerHTML: '' };
  globalThis.document = { getElementById: (id) => (id === 'hist-ledger' ? el : null), querySelector: () => null }; return el; };
const ok = (b) => Promise.resolve({ ok: true, json: async () => b });

test('AC1: history list requested immediately, only needing the repo', async () => {
  _histResetLedgerCache(); ledger(); const urls = [];
  globalThis.fetch = (u) => { urls.push(String(u)); return ok({ sprints: [], history_total: 0 }); };
  await _histLoadLedger('o/p');
  assert.ok(urls.some((u) => u.startsWith('/api/sprints/history?') && u.includes('project=o%2Fp')), urls.join());
  assert.ok(!urls.some((u) => /home|preflight|runs/.test(u)), urls.join());
});

test('AC3: hung history request aborts to error + Retry, not skeleton', async () => {
  _histResetLedgerCache(); const el = ledger();
  const realST = globalThis.setTimeout;
  globalThis.setTimeout = (f, ms) => realST(f, ms >= 1000 ? 0 : ms);
  globalThis.fetch = (u, o) => String(u).includes('/api/sprints/history?')
    ? new Promise((_, rej) => o?.signal?.addEventListener('abort', () => rej(new Error('aborted'))))
    : ok({});
  try { await _histLoadLedger('o/p'); } finally { globalThis.setTimeout = realST; }
  assert.ok(el.innerHTML.includes('hist-ledger-error'), el.innerHTML);
  assert.ok(el.innerHTML.includes('Retry'));
  assert.ok(!el.innerHTML.includes('hist-ledger-skeleton'));
});

test('AC3: failed response shows error + Retry', async () => {
  _histResetLedgerCache(); const el = ledger();
  globalThis.fetch = (u) => String(u).includes('/api/sprints/history?')
    ? Promise.reject(new Error('net')) : ok({});
  await _histLoadLedger('o/p');
  assert.ok(el.innerHTML.includes('Retry') && el.innerHTML.includes('role="alert"'));
});

test('AC1: unresolved repo shows loading (not "No sprint history"), fires no fetch', async () => {
  _histResetLedgerCache(); const el = ledger(); let n = 0;
  globalThis.fetch = () => { n++; return ok({}); };
  await _histLoadLedger('');
  assert.equal(n, 0);
  assert.ok(el.innerHTML.includes('hist-ledger-skeleton'), el.innerHTML);
  assert.ok(!el.innerHTML.includes('No sprint history'));
});
