import test from 'node:test';
import assert from 'node:assert/strict';

if (typeof globalThis.window === 'undefined') globalThis.window = globalThis;
globalThis.document = { getElementById: () => null, querySelector: () => null };
const _noop = () => {};
globalThis.escHtml = (s) => String(s);
globalThis.sprintLabelDisplay = (s) => String(s);
globalThis._slug = 'test-project';
globalThis._cachedFullRepo = { 'test-project': 'owner/test' };
globalThis._smgmtAnySprintRunning = false;
globalThis._smgmtBySprint = {};
for (const n of ['_smgmtUpdateSubnav','finishSprintAndWait','bulkCompleteLineageAndWait','_smgmtBoardLock','_smgmtBoardProgress','_smgmtBoardLog','_smgmtBoardFinish','loadSprintMgmt','requestAnimationFrame']) globalThis[n] = _noop;
globalThis._nextSprintSublabel = (l) => l + '.1';
globalThis.CSS = { escape: (s) => s };

import { _histLoadLedger, _histLoadMore, _histResetLedgerCache, _histMergePage }
  from '../../apps/dashboard/static/src/sprint-board/history.js';

const mk = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => ({
  label: 'sprint-' + (b - i), project: 'owner/test', lifecycle_state: 'ready_to_merge', issues: [],
}));
const ledger = { innerHTML: '' };
const chips = { innerHTML: '' };
function setup(handler) {
  _histResetLedgerCache();
  ledger.innerHTML = '';
  globalThis.document = { getElementById: (id) => (id === 'hist-ledger' ? ledger : id === 'hist-status-chips' ? chips : null), querySelector: () => null };
  const urls = [];
  globalThis.fetch = async (url) => {
    urls.push(String(url));
    if (String(url).includes('/settings')) return { ok: false };
    return handler(String(url));
  };
  return urls;
}
const page = (url) => {
  const off = Number(/offset=(\d+)/.exec(url)?.[1] ?? 0);
  const lim = Number(/limit=(\d+)/.exec(url)?.[1] ?? 0);
  const top = 155 - off;
  return { ok: true, json: async () => ({ total: 155, sprints: mk(Math.max(1, top - lim + 1), top) }) };
};

test('AC2: first load requests 20; Show older appends next 20, no duplicates', async () => {
  const urls = setup(page);
  await _histLoadLedger('owner/test', { force: true });
  assert.match(urls.find((u) => u.includes('/history')), /limit=20/);
  assert.equal(globalThis._histLedgerData.length, 20);
  assert.ok(ledger.innerHTML.includes('Show older'));
  await _histLoadMore();
  assert.match(urls.at(-1), /offset=20/);
  const labels = globalThis._histLedgerData.map((s) => s.label);
  assert.equal(labels.length, 40);
  assert.equal(new Set(labels).size, 40);
});

test('AC2b: merge drops duplicates', () => {
  assert.equal(_histMergePage(mk(1, 3), mk(2, 5)).length, 5);
});

test('AC3: All chip shows API total', async () => {
  setup(page);
  await _histLoadLedger('owner/test', { force: true });
  assert.match(chips.innerHTML, /data-status="all"[^>]*>All\s*(?:<span[^>]*>)?155</);
});

test('AC4: failed request shows error row with Retry, no skeleton', async () => {
  setup(async () => { throw new Error('boom'); });
  await _histLoadLedger('owner/test', { force: true });
  assert.ok(ledger.innerHTML.includes('hist-ledger-error'));
  assert.ok(/Retry/.test(ledger.innerHTML));
  assert.ok(!ledger.innerHTML.includes('hist-ledger-skeleton'));
});

test('AC4b: Show older failure shows Retry', async () => {
  let fail = false;
  setup(async (u) => { if (fail) throw new Error('x'); return page(u); });
  await _histLoadLedger('owner/test', { force: true });
  fail = true;
  await _histLoadMore();
  assert.ok(/Retry/.test(ledger.innerHTML));
  assert.equal(globalThis._histLedgerData.length, 20);
});
