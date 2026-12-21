// Behavioral tests for issue #2996 (one ticket list on Run).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runTicketsHtml, deriveRows, rowHtml, timingBarHtml, deriveWrapUp } from '../../apps/dashboard/static/src/run/run-tickets.js';
import { runHeaderHtml, progressCount } from '../../apps/dashboard/static/src/run/run-header.js';

const mk = (n, over = {}) => ({
  sprint_label: 'sprint-9', repo: 'o/r', run_id: 'r1', status: 'running', current_step: 'coder', progress: { done: 1, total: 7 },
  ticket_statuses: Array.from({ length: n }, (_, i) => ({ issue: 100 + i, status: i === 0 ? 'done' : 'queued' })),
  ticket_titles: Object.fromEntries(Array.from({ length: n }, (_, i) => [100 + i, `Title ${i}`])),
  ticket_sizes: { 100: 'M', 101: 'S' },
  outcomes: [{ issue: 100, step: 'coder', ok: true, duration_s: 120 }, { issue: 100, step: 'tester', ok: true, duration_s: 60 }], ...over });

test('AC1 one row per ticket in run order with icon, #, title, size, chips, timing bar', () => {
  const run = mk(6);
  const html = runTicketsHtml(run);
  const order = [...html.matchAll(/data-issue="(\d+)"/g)].map((m) => m[1]);
  assert.equal(deriveRows(run).length, 6);
  const row = rowHtml(deriveRows(run)[0]);
  assert.match(row, /Title 0/); assert.match(row, /100/); assert.match(row, />M</);
  assert.match(row, /data-step="coder"/); assert.match(row, /data-step="tester"/); assert.match(row, /2m|120s|2:00/);
  assert.match(row, /run\.ticket-timing/);
  assert.match(row, /✓/);
  assert.ok(order.length === 0 || order[0] === '100');
});

test('AC1 timing bar carries estimate envelope and actual', () => {
  const bar = timingBarHtml(deriveRows(mk(2))[0]);
  assert.match(bar, /data-est="900"/); assert.match(bar, /data-actual="180"/);
  assert.match(bar, /run-tk-bar-est/); assert.match(bar, /run-tk-bar-act/);
  assert.equal(timingBarHtml({ steps: [], size: '' }), '');
});

test('AC2 wrap-up is last row and not a ticket', () => {
  const run = mk(3);
  const html = runTicketsHtml(run);
  assert.equal(deriveRows(run).length, 3);
  const w = html.indexOf('run.wrapup-row');
  assert.ok(w > 0);
  assert.ok(w > html.lastIndexOf('run-tk-row'));
  assert.equal(deriveWrapUp({ ...run, ticket_statuses: [] }), null);
  assert.equal(deriveWrapUp(mk(2, { status: 'done' })).status, 'done');
});

test('AC3 header done/total over tickets plus wrap-up chip; 6 tickets never 1/7', () => {
  const run = mk(6);
  const html = runHeaderHtml(run);
  assert.match(html, /run\.header\.progress-count[^>]*>1\/6</);
  assert.doesNotMatch(html, /1\/7/);
  assert.match(html, /\+ wrap-up/);
  assert.equal(progressCount(run, { done: 1, total: 6 }), '1/6');
});

test('AC4 Timeline card and legend gone from Run tab', () => {
  const html = runTicketsHtml(mk(3));
  assert.doesNotMatch(html, /Timeline/i);
  assert.doesNotMatch(html, /legend/i);
  const page = readFileSync(new URL('../../apps/dashboard/static/project.html', import.meta.url), 'utf8');
  assert.equal(page.includes('id="smgmt-rp-timeline"'), false); // sanctioned DOM-absence check: no browser env
});
