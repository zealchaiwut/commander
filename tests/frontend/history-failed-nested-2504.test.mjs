/** #2504: failed tickets inline + nested child sprints in History.
 * Run: node --test tests/frontend/history-failed-nested-2504.test.mjs */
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
const count = (html, re) => (html.match(re) || []).length;

test('AC1/2: sprint card with failed tickets lists number and title inline', async () => {
  const html = await render([
    mk('sprint-10', 'failed', { failed_tickets: [
      { ticket_id: 101, title: 'Broken widget' }, { ticket_id: 102, title: 'Other bug' } ] }),
  ]);
  assert.equal(count(html, /data-ref="history\.sprint-card"/g), 1);
  assert.equal(count(html, /data-ref="history\.failed-ticket"/g), 2);
  for (const s of ['#101', '#102', 'Broken widget', 'Other bug']) assert.ok(html.includes(s), s);
});

test('AC3: no failed tickets -> no list and no placeholder', async () => {
  const html = await render([mk('sprint-11', 'completed')]);
  assert.equal(count(html, /data-ref="history\.sprint-card"/g), 1);
  assert.ok(!html.includes('hist-failed-inline'));
  assert.ok(!html.includes('history.failed-ticket'));
});

test('AC4/5/7: children nested in parent card, ascending k, show name', async () => {
  const html = await render([
    mk('sprint-20', 'partial_finished'),
    mk('sprint-20.2', 'completed'),
    mk('sprint-20.1', 'failed'),
    mk('sprint-20.10', 'completed'),
  ]);
  assert.equal(count(html, /data-ref="history\.sprint-card"/g), 1);
  assert.equal(count(html, /data-ref="history\.child-sprint"/g), 3);
  const parentStart = html.indexOf('data-ref="history.sprint-card"');
  const firstChild = html.indexOf('data-ref="history.child-sprint"');
  assert.ok(firstChild > parentStart);
  const i1 = html.indexOf('sprint-20.1<'), i2 = html.indexOf('sprint-20.2<'), i10 = html.indexOf('sprint-20.10<');
  const order = [html.search(/data-label="sprint-20\.1"/), html.search(/data-label="sprint-20\.2"/), html.search(/data-label="sprint-20\.10"/)];
  assert.ok(order[0] > 0 && order[0] < order[1] && order[1] < order[2], order.join());
  assert.ok(html.includes('hist-child-wrap'));
  void i1; void i2; void i10;
});

test('AC6: orphan child still renders as top-level card', async () => {
  const html = await render([mk('sprint-30.1', 'completed'), mk('sprint-30.2', 'failed')]);
  assert.ok(html.includes('data-label="sprint-30.1"'));
  assert.ok(html.includes('data-label="sprint-30.2"'));
  assert.equal(count(html, /data-ref="history\.sprint-card"/g), 2);
  assert.equal(count(html, /data-ref="history\.child-sprint"/g), 0);
});
