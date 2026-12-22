import test from 'node:test';
import assert from 'node:assert/strict';
import { shouldShowSuggestion } from '../../apps/dashboard/static/src/settings/estimation.js';

test('hidden within 20%', () => {
  assert.equal(shouldShowSuggestion(10, 10), false);
  assert.equal(shouldShowSuggestion(12, 10), false); // exactly 20%
  assert.equal(shouldShowSuggestion(8, 10), false);
});
test('shown beyond 20%', () => {
  assert.equal(shouldShowSuggestion(12.1, 10), true);
  assert.equal(shouldShowSuggestion(7, 10), true);
});
test('invalid input hidden', () => {
  assert.equal(shouldShowSuggestion(5, 0), false);
  assert.equal(shouldShowSuggestion(null, 10), false);
  assert.equal(shouldShowSuggestion(NaN, 10), false);
});
