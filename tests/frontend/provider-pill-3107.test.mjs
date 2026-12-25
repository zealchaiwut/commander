import test from 'node:test';
import assert from 'node:assert/strict';
import { rowHtml } from '../../apps/dashboard/static/src/overview/projects-table.js';
import { runHeaderHtml } from '../../apps/dashboard/static/src/run/run-header.js';

const row = (o) => rowHtml({ repo: 'o/a', slug: 'a', name: 'A', color: 'blue', status: 'running',
  sprint: 'sprint-9', counts: { total: 4, done: 1, failed: 0, running: 1 }, ...o });
const run = (o = {}) => ({ status: 'running', sprint_label: 'sprint-9', ticket_statuses: [], ...o });

test('projects table: ica and claude pills with distinct colours', () => {
  const a = row({ provider: 'ica' }), b = row({ provider: 'subscription' });
  assert.match(a, /data-provider="ica"[^>]*background:#F3E8FF[^>]*>claude-ica</);
  assert.match(b, /data-provider="subscription"[^>]*background:#FFEDD5[^>]*>claude</);
});
test('projects table: no pill for legacy or idle', () => {
  assert.doesNotMatch(row({}), /data-provider/);
  assert.doesNotMatch(row({ provider: null }), /data-provider/);
  assert.doesNotMatch(row({ status: 'idle', provider: 'ica' }), /data-provider/);
});
test('run header: pill shown for ica/subscription, none for legacy', () => {
  assert.match(runHeaderHtml(run({ provider: 'ica' })), /data-ref="run.header.provider"[^>]*>claude-ica</);
  assert.match(runHeaderHtml(run({ provider: 'subscription' })), /data-ref="run.header.provider"[^>]*>claude</);
  assert.doesNotMatch(runHeaderHtml(run()), /run.header.provider/);
});
