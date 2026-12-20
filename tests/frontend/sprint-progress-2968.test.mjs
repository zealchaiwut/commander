import test from 'node:test';
import assert from 'node:assert/strict';
import { snapshotProgress, progressText } from '../../apps/dashboard/static/src/shared/sprint-progress.js';
import { planProgress } from '../../apps/dashboard/static/src/sprint-board/plan-rows.js';
import { progressCount } from '../../apps/dashboard/static/src/run/run-header.js';
import { progressHtml } from '../../apps/dashboard/static/src/overview/projects-table.js';

const snap = { progress: { done: 2, total: 6 }, done_count: 3, failed_count: 0, skipped_count: 0, total_count: 6 };

test('AC1/2/5a: all surfaces read the same snapshot value', () => {
  assert.deepEqual(snapshotProgress(snap, {}), { done: 2, total: 6 });
  assert.deepEqual(planProgress(snap, 9), { done: 2, total: 6 });
  assert.equal(progressCount(snap, { done: 3, total: 6 }), '2/6');
  assert.equal(progressText(snap, { done: 3, total: 6 }), '2/6');
});

test('AC5b: mismatching other data resolves to snapshot', () => {
  assert.equal(progressCount(snap, { done: 5, total: 9 }), '2/6');
  assert.deepEqual(planProgress(snap, 99), { done: 2, total: 6 });
  assert.deepEqual(snapshotProgress(snap, { done: 7, total: 7 }), { done: 2, total: 6 });
});

test('fallback only when snapshot has no progress', () => {
  assert.deepEqual(snapshotProgress({}, { done: 1, total: 4 }), { done: 1, total: 4 });
  assert.deepEqual(snapshotProgress(null, null), { done: 0, total: 0 });
});
