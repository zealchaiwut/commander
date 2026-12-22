import test from 'node:test';
import assert from 'node:assert/strict';
import { headerFreshness } from '../../apps/dashboard/static/src/shell/refresh-state.js';

test('stale text only when Paused', () => {
  const t = 'Showing data from 5 min ago';
  assert.equal(headerFreshness('offline', t).staleText, t);
  assert.equal(headerFreshness('paused', t).staleText, t);
  assert.equal(headerFreshness('live', t).staleText, '');
  assert.equal(headerFreshness('pending', t).staleText, '');
  assert.equal(headerFreshness('offline', '').staleText, '');
});
