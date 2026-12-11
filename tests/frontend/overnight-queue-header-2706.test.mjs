import test from 'node:test';
import assert from 'node:assert/strict';
import { runHeaderHtml, overnightQueueLabel } from '../../apps/dashboard/static/src/run/run-header.js';

test('header shows Overnight queue 2/5 when active', () => {
  assert.equal(overnightQueueLabel({ id: 'q', completed: 2, total: 5 }), 'Overnight queue 2/5');
  assert.match(runHeaderHtml(null, { queue: { id: 'q', completed: 2, total: 5 } }), /Overnight queue 2\/5/);
});

test('header hides queue when none active', () => {
  assert.equal(overnightQueueLabel(null), '');
  assert.doesNotMatch(runHeaderHtml(null, { queue: null }), /Overnight queue/);
  assert.doesNotMatch(runHeaderHtml(null), /Overnight queue/);
});
