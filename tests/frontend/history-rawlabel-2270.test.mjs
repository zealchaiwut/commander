/** #2270: removing unused rawLabel locals must not change history rendering.
 * Run: node --test tests/frontend/history-rawlabel-2270.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';

if (typeof globalThis.window === 'undefined') globalThis.window = globalThis;
globalThis.document = { getElementById: () => null, querySelector: () => null };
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

const { _histVerbsHtml, _histHeadActionsHtml } = await import('../../apps/dashboard/static/src/sprint-board/history.js');

for (const s of [
  { label: 'sprint-7', status: 'completed', repo: 'o/p' },
  { label: 'sprint-8', status: 'failed', repo: 'o/p' },
  { label: '', status: 'completed' },
  {},
]) {
  test(`renders without throwing and without re-run button: ${JSON.stringify(s)}`, () => {
    for (const fn of [_histVerbsHtml, _histHeadActionsHtml]) {
      const html = fn(s);
      assert.equal(typeof html, 'string');
      assert.ok(!/re-?run/i.test(html), 'no Re-run button expected');
    }
  });
}
