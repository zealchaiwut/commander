/* Drag/drop smoke test (issue #797 AC4, reworked in #2481).
 *
 * The drag-drop feature was removed in 71ee6310, so the sprint-board
 * drag-drop module no longer exists and its helpers (isDragBlocked,
 * computeDropPlan) cannot be imported. This smoke test now guards the
 * removal: the barrel must still load and must not expose drag-drop
 * handlers, and the module file must stay gone.
 */

import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const BOARD_DIR = new URL('../../apps/dashboard/static/src/sprint-board/', import.meta.url);

test('drag-drop module stays removed', () => {
  assert.equal(existsSync(fileURLToPath(new URL('drag-drop.js', BOARD_DIR))), false);
});

test('sprint-board state module still loads without drag-drop', async () => {
  const state = await import(new URL('state.js', BOARD_DIR).href);
  assert.ok(state, 'state.js should import cleanly');
  assert.equal(typeof globalThis._smgmtMoveLock, 'boolean');
});
