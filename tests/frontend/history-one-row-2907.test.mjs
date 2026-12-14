/** #2907: one History row design for every sprint state.
 * Run: node --test tests/frontend/history-one-row-2907.test.mjs */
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
const mk = (label, st, extra = {}) => ({ label, lifecycle_state: st, status: st, repo: 'o/p', issues: [{ number: 7, title: 'T' }], ...extra });
async function render(sprints) {
  globalThis.fetch = async () => ({ ok: true, json: async () => ({ sprints }) });
  H._histSetStatusFilter('all'); H._histSearchChange('');
  await H._histLoadLedger('o/p', { force: true });
  return els['hist-ledger'].innerHTML;
}

test('AC1: merged/completed/partial/failed rows share the same row component', () => {
  const fixtures = [
    mk('sprint-1', 'merged', { pr_url: 'https://x/pr/1', pr_number: 1 }),
    mk('sprint-2', 'completed'),
    mk('sprint-3', 'partial'),
    mk('sprint-4', 'failed', { failed_tickets: [{ ticket_id: 9, title: 'Bad' }] }),
  ];
  const rows = fixtures.map((s) => H._histRowHtml(s, null, {}));
  for (const r of rows) {
    assert.match(r, /^<div class="hist-row"/);
    assert.ok(r.includes('hist-row-right'));
    assert.ok(r.includes('hist-row-title'));
  }
  const sig = (r) => r.match(/class="[^"]*"/g).filter((c) => /hist-row(?!-)|hist-row-right|hist-row-title|hist-chev/.test(c)).join('|');
  assert.equal(new Set(rows.map(sig)).size, 1);
});

test('AC1: child rows use same height class plus indent modifier', () => {
  const r = H._histRowHtml(mk('sprint-2.1', 'completed'), null, { child: true });
  assert.match(r, /class="hist-row hist-row--child"/);
});

test('AC: failed tickets render one muted line with destination, no bare red ids', () => {
  const html = H._histFailedInlineHtml(mk('sprint-5', 'completed', { failed_tickets: [
    { ticket_id: 1708, title: 'Alpha' }, { ticket_id: 1710, title: 'Beta', moved_to: 'sprint-131' } ] }));
  assert.match(html, /2 not done:/);
  assert.ok(html.includes('#1708') && html.includes('Alpha') && html.includes('→ backlog'));
  assert.ok(html.includes('#1710') && html.includes('Beta') && html.includes('→ sprint-131'));
  assert.equal((html.match(/<p /g) || []).length, 1);
  assert.ok(html.includes('hist-notdone'));
  assert.equal(H._histFailedInlineHtml(mk('s', 'completed')), '');
});

test('AC: ledger renders one row per sprint for all states', async () => {
  const html = await render([
    mk('sprint-1', 'merged'), mk('sprint-2', 'completed'), mk('sprint-3', 'partial'),
    mk('sprint-4', 'failed', { failed_tickets: [{ ticket_id: 9, title: 'Bad' }] }),
  ]);
  assert.equal((html.match(/<div class="hist-row"/g) || []).length, 4);
});
