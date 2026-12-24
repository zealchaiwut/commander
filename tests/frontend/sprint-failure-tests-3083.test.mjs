// Behavioral tests for issue #3083 (Run page names the new failures).
import test from 'node:test';
import assert from 'node:assert/strict';
import { sprintFailureHtml } from '../../apps/dashboard/static/src/run/run-header.js';

const run = (o = {}) => ({
  run_id: 'r1', sprint_failure: { step: 'full_suite', message: 'Full suite: 2 new failures', log_path: '/tmp/g.log' },
  sprint_failure_tests: ['tests/a.py::test_x', 'tests/b.py::test_<y>'], ...o,
});

test('names each new failing test, escaped', () => {
  const h = sprintFailureHtml(run());
  assert.match(h, /tests\/a\.py::test_x/);
  assert.match(h, /test_&lt;y&gt;/);
});
test('no test list when none given', () => {
  assert.doesNotMatch(sprintFailureHtml(run({ sprint_failure_tests: null })), /sprint-failure-tests/);
});
test('long list is capped', () => {
  const many = Array.from({ length: 25 }, (_, i) => `t.py::t${i}`);
  assert.match(sprintFailureHtml(run({ sprint_failure_tests: many })), /and 5 more/);
});
