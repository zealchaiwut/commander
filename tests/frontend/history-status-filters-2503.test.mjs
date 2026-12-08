/** #2503: History shows all sprints, status chips, search, tidy chip.
 * Run: node --test tests/frontend/history-status-filters-2503.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';

if (typeof globalThis.window === 'undefined') globalThis.window = globalThis;
const els = { 'hist-ledger': { innerHTML: '' }, 'hist-status-chips': { innerHTML: '' } };
globalThis.document = { getElementById: (id) => els[id] || null, querySelector: () => null };
const _noop = () => {};
globalThis.escHtml = (s) => String(s);
globalThis.sprintLabelDisplay = (s) => String(s);
globalThis._slug = 'p';
globalThis._cachedFullRepo = { p: 'o/p' };
globalThis._smgmtAnySprintRunning = false;
globalThis._smgmtBySprint = {};
globalThis._smgmtUpdateSubnav = _noop;
globalThis._nextSprintSublabel = (l) => l + '.1';
for (const n of ['finishSprintAndWait','bulkCompleteLineageAndWait','_smgmtBoardLock','_smgmtBoardProgress','_smgmtBoardLog','_smgmtBoardFinish','loadSprintMgmt','requestAnimationFrame']) globalThis[n] = _noop;
globalThis.CSS = { escape: (s) => s };
globalThis.fetch = () => { throw new Error('no live fetch'); };

const H = await import('../../apps/dashboard/static/src/sprint-board/history.js');

const mk = (n, st, extra = {}) => ({ label: `sprint-${n}`, lifecycle_state: st, status: st, repo: 'o/p', issues: [{ number: n * 10, title: `Thing ${n}` }], ...extra });
const SPRINTS = [
  mk(1, 'completed'), mk(2, 'failed'), mk(3, 'partial_finished'),
  mk(4, 'ready_to_merge'), mk(5, 'waiting_uat'), mk(6, 'running'),
];
const urls = [];
async function load(sprints) {
  globalThis.fetch = async (u) => { urls.push(String(u)); return { ok: true, json: async () => ({ sprints }) }; };
  await H._histLoadLedger('o/p', { force: true });
}
const shown = () => (els['hist-ledger'].innerHTML.match(/sprint-\d+/g) || []);
const has = (n) => new RegExp(`sprint-${n}(?!\\d)`).test(els['hist-ledger'].innerHTML);
const chipsOn = () => [...els['hist-status-chips'].innerHTML.matchAll(/hist-status-chip on" data-status="(\w+)"/g)].map((m) => m[1]);

test('AC1/2: all sprints listed by default, chips rendered, All selected, no active-only', async () => {
  H._histSetStatusFilter('all'); H._histSearchChange('');
  await load(SPRINTS);
  const hist = urls.find((u) => u.includes('/api/sprints/history'));
  assert.ok(hist && !hist.includes('active_only'), 'history request not active-only: ' + hist);
  for (const n of [1, 2, 3, 4, 5, 6]) assert.ok(has(n), `sprint-${n} listed`);
  const chips = els['hist-status-chips'].innerHTML;
  for (const l of ['All', 'Failed tickets', 'Partial', 'Ready to merge', 'Waiting UAT', 'Done']) assert.ok(chips.includes(l), l);
  assert.deepEqual(chipsOn(), ['all']);
  assert.ok(!/active only/i.test(els['hist-ledger'].innerHTML + chips));
});

test('AC3: status chip narrows list, All restores, exactly one selected', () => {
  for (const [key, n] of [['failed', 2], ['partial', 3], ['ready', 4], ['uat', 5], ['done', 1]]) {
    H._histSetStatusFilter(key);
    assert.deepEqual(chipsOn(), [key]);
    for (const m of [1, 2, 3, 4, 5, 6]) assert.equal(has(m), m === n, `${key}: sprint-${m}`);
  }
  H._histSetStatusFilter('all');
  assert.deepEqual(chipsOn(), ['all']);
  for (const m of [1, 2, 3, 4, 5, 6]) assert.ok(has(m));
});

test('AC4: search combines with status chip', () => {
  H._histSetStatusFilter('all');
  H._histSearchChange('sprint-3');
  assert.ok(has(3)); assert.ok(!has(1));
  H._histSetStatusFilter('failed');
  assert.ok(!has(3) && !has(2), 'status AND text');
  H._histSearchChange('Thing 2');
  assert.ok(has(2) && !has(3));
});

test('AC5: empty state when nothing matches', () => {
  H._histSetStatusFilter('all');
  H._histSearchChange('zzz-no-match');
  const html = els['hist-ledger'].innerHTML;
  assert.ok(html.includes('data-ref="history.empty"'));
  assert.ok(shown().length === 0);
  H._histSearchChange('');
});

test('AC6/7: single tidy chip with combined count, no old banners; list on click; hidden at 0', async () => {
  H._histSetStatusFilter('all');
  const withTidy = [
    mk(1, 'completed', { reconciliation: { all_clear: false, checks: [
      { name: 'sprint_pr', ok: false }, { name: 'stale_labels', ok: false, tickets: [{ issue: 1, labels: ['SIT'] }] }] } }),
    mk(2, 'completed', { reconciliation: { all_clear: false, checks: [{ name: 'stale_labels', ok: false }] } }),
  ];
  await load(withTidy);
  let html = els['hist-ledger'].innerHTML;
  assert.ok(!html.includes('hist-loose-end-band'), 'no banner');
  assert.equal((html.match(/data-ref="history.tidy-chip"/g) || []).length, 1);
  assert.ok(html.includes('⚠ 3 to tidy'));
  assert.ok(!html.includes('hist-tidy-list'));
  H._histToggleTidy();
  html = els['hist-ledger'].innerHTML;
  assert.ok(html.includes('hist-tidy-list'));
  assert.equal((html.match(/<li>/g) || []).length, 2);
  H._histToggleTidy();
  await load(SPRINTS);
  assert.ok(!els['hist-ledger'].innerHTML.includes('history.tidy-chip'), 'hidden when 0');
});
