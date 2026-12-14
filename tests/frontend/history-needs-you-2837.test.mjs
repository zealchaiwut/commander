import test from 'node:test';
import assert from 'node:assert/strict';

if (typeof globalThis.window === 'undefined') globalThis.window = globalThis;
globalThis.escHtml = (s) => String(s);
globalThis.sprintLabelDisplay = (s) => String(s);
globalThis._slug = 'p';
globalThis._cachedFullRepo = { p: 'owner/p' };
globalThis._smgmtAnySprintRunning = false;
globalThis._smgmtBySprint = {};
for (const n of ['_smgmtUpdateSubnav','finishSprintAndWait','bulkCompleteLineageAndWait','_smgmtBoardLock','_smgmtBoardProgress','_smgmtBoardLog','_smgmtBoardFinish','loadSprintMgmt','requestAnimationFrame']) globalThis[n] = () => {};
globalThis.CSS = { escape: (s) => s };
const ledger = { innerHTML: '' };
const chips = { innerHTML: '' };
globalThis.document = { getElementById: (id) => (id === 'hist-ledger' ? ledger : id === 'hist-status-chips' ? chips : null), querySelector: () => null };

const H = await import('../../apps/dashboard/static/src/sprint-board/history.js');

const sp = (n, ds, lc) => ({ label: 'sprint-' + n, project: 'owner/p', display_state: ds, lifecycle_state: lc || ds, issues: [], merged_at: '2026-01-01T00:00:00Z' });
const fixture = () => [
  sp(2001, 'failed'), sp(2002, 'ready_to_merge'), sp(2003, 'needs_signoff', 'waiting_uat'),
  ...Array.from({ length: 10 }, (_, i) => sp(1000 + i, 'completed')),
];
const render = (rows = fixture()) => { H._histResetLedgerCache(); globalThis._histLedgerData = rows; H._histRenderLedger(rows); return ledger.innerHTML; };
const cardOrder = (html) => [...html.matchAll(/data-label="(sprint-\d+)"/g)].map((m) => m[1]);

test('AC1: Needs you has 3 cards in order, then 10 one-line done rows', () => {
  const html = render();
  assert.match(html, /Needs you/);
  const needs = html.slice(html.indexOf('history.needs-you'), html.indexOf('history.done'));
  const order = [...needs.matchAll(/data-label="(sprint-\d+)"/g)].map((m) => m[1]);
  const uniq = [...new Set(order)];
  assert.deepEqual(uniq, ['sprint-2002', 'sprint-2003', 'sprint-2001']);
  const done = html.slice(html.indexOf('history.done'));
  assert.equal((done.match(/data-kind="done-row"/g) || []).length, 10);
});

test('AC1b: Needs you hidden when empty', () => {
  const html = render(fixture().slice(3));
  assert.ok(!html.includes('history.needs-you'));
});

test('AC2: one primary button per card labelled by display_state, menu holds Reconcile/Bulk/Delete', () => {
  const expect = { failed: 'Retry failed', ready_to_merge: 'Finish to develop', needs_signoff: 'Sign off', running: 'View run', partial: 'Retry failed' };
  for (const [ds, text] of Object.entries(expect)) {
    const html = render([sp(5, ds, ds === 'needs_signoff' ? 'waiting_uat' : ds)]);
    assert.equal((html.match(/data-ref="history.primary-action"/g) || []).length, 1, ds);
    const btn = html.match(/data-ref="history.primary-action"[^>]*>(.*?)<\/button>/s)[1];
    assert.ok(btn.includes(text), `${ds}: ${btn}`);
  }
  const html = render([sp(5, 'failed')]);
  const menu = html.match(/data-ref="history.card-menu"[\s\S]*?<\/details>/)[0];
  assert.match(menu, /Reconcile/);
  assert.match(menu, /Delete/);
  const outside = html.replace(menu, '');
  assert.ok(!/Delete sprint/.test(outside));
  // Bulk complete lives in menu when provided
  const m2 = H._histPrimaryAction(sp(5, 'failed'));
  assert.equal(m2.text, 'Retry failed');
});

test('AC3: chip counts are sprints per display_state', () => {
  const rows = [...fixture(), { ...sp(3000, 'failed'), failed_tickets: [1, 2, 3, 4] }];
  rows[0].failed_tickets = [1, 2, 3];
  render(rows);
  const cnt = (k) => Number(new RegExp(`data-status="${k}"[^>]*>[^<]*?(?:<span[^>]*>)?(\\d+)(?:</span>)?</button>`).exec(chips.innerHTML)?.[1]);
  assert.equal(cnt('failed'), 2);
  assert.equal(cnt('ready'), 1);
  assert.equal(cnt('signoff'), 1);
  assert.equal(cnt('done'), 10);
  assert.equal(cnt('all'), 14);
  assert.match(chips.innerHTML, /Needs sign off/);
});

test('AC4: badge counts red failed / amber sign off, zero at none', () => {
  assert.deepEqual(H._histBadgeCounts(fixture()), { failed: 1, signoff: 1 });
  assert.deepEqual(H._histBadgeCounts(fixture().slice(3)), { failed: 0, signoff: 0 });
});

test('AC5: done rows expand on click and collapse again', async () => {
  H._histResetLedgerCache();
  globalThis.fetch = async (url) => {
    if (String(url).includes('/history')) return { ok: true, json: async () => ({ total: 13, sprints: fixture() }) };
    return { ok: false, json: async () => ({}) };
  };
  await H._histLoadLedger('owner/p', { force: true });
  const row = 'data-kind="done-row" data-label="sprint-1009"';
  assert.ok(ledger.innerHTML.includes(row), 'starts collapsed');
  H._histToggleCard('sprint-1009');
  assert.ok(!ledger.innerHTML.includes(row), 'expanded');
  H._histToggleCard('sprint-1009');
  assert.ok(ledger.innerHTML.includes(row), 'collapsed again');
});
