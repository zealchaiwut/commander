// Behavioral tests for issue #3001.
import test from 'node:test';
import assert from 'node:assert/strict';
import { baselineChipHtml } from '../../apps/dashboard/static/src/run/run-first-paint.js';
import { idleHtml } from '../../apps/dashboard/static/src/run/run-log-events.js';

test('AC1: no baseline -> amber chip, link, no raw path', () => {
  const html = baselineChipHtml({ exists: false, summary: 'none', path: '/Users/x/.commander/baseline.json' });
  assert.match(html, /No test baseline: record one/);
  assert.match(html, /<a [^>]*href="https?:\/\//);
  assert.match(html, /amber/);
  assert.ok(!html.includes('/Users/x'));
  assert.ok(!html.includes('baseline.json'));
});
test('AC1: baseline present -> no chip', () => {
  assert.equal(baselineChipHtml({ exists: true, path: '/p' }), '');
  assert.equal(baselineChipHtml(null), '');
});
test('AC2: finished failed run shows result and reason, no skeleton', () => {
  const html = idleHtml({ last_run: { status: 'failed', sprint_label: 'sprint-9',
    finished_at: new Date().toISOString(), reason: 'tester 3 tests failed' }, next_sprint: null });
  assert.match(html, /failed/);
  assert.match(html, /tester 3 tests failed/);
  assert.ok(!/skeleton/i.test(html));
});
test('AC2: done run shows result', () => {
  const html = idleHtml({ last_run: { status: 'done', sprint_label: 'sprint-9',
    finished_at: new Date().toISOString(), reason: null }, next_sprint: null });
  assert.match(html, /done/);
  assert.ok(!/skeleton/i.test(html));
});
