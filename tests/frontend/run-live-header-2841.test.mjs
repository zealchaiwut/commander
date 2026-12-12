// Behavioral tests for issue #2841 (Run tab live header).
import test from 'node:test';
import assert from 'node:assert/strict';
import { runHeaderHtml, countsLine, runDotVisible, skipLabel } from '../../apps/dashboard/static/src/run/run-header.js';
import { idleHtml } from '../../apps/dashboard/static/src/run/run-log-events.js';

const NOW = Date.parse('2026-11-30T11:20:00Z');
const mk = (n, s, start) => Array.from({ length: n }, (_, i) => ({ issue: start + i, status: s }));
const fixture = () => ({
  status: 'running', sprint_label: 'sprint-1031', current_issue: 2408, started_by: 'claude-code',
  started_at: '2026-11-30T09:41:00Z', overnight_retries: 1, sprint_branch: 'sprint/sprint-1031', run_id: 'run-abc',
  ticket_statuses: [...mk(7, 'done', 1), ...mk(2, 'failed', 10), { issue: 2408, status: 'running' }, ...mk(7, 'queued', 20)],
});

test('test_run_live_header__segment_widths_and_counts', () => {
  const html = runHeaderHtml(fixture(), { now: NOW });
  const w = (st) => Number(new RegExp(`run-hdr-group" data-state="${st}" data-width="([\\d.]+)"`).exec(html)[1]);
  assert.equal(w('done'), +(7 / 17 * 100).toFixed(2));
  assert.equal(w('failed'), +(2 / 17 * 100).toFixed(2));
  assert.equal(w('running'), +(1 / 17 * 100).toFixed(2));
  assert.equal(countsLine(fixture()), '7 done · 2 failed · 1 running · 7 queued');
  assert.match(html, /progress-count">7\/17</);
});

test('test_run_live_header__elapsed_remaining_format', () => {
  const r = fixture();
  r.outcomes = [{ issue: 1, ok: true, duration_s: 600 }, { issue: 2, ok: true, duration_s: 600 }];
  const now = Date.parse('2026-11-30T10:51:00Z'); // 1h10m after start
  const html = runHeaderHtml(r, { now });
  assert.match(html, /Elapsed 1h 10m/);
  assert.match(html, /Est\. remaining ~\d+[hm]/);
  assert.match(html, /sprint\/sprint-1031/);
});

test('test_run_live_header__idle_single_message', () => {
  const html = idleHtml({ last_run: { status: 'failed', sprint_label: 'sprint-1030', finished_at: '2026-11-30T12:25:20.932505+00:00' }, next_sprint: null },
    Date.parse('2026-12-13T13:00:00Z'));
  assert.equal((html.match(/No sprint is running/g) || []).length, 1);
  assert.doesNotMatch(html, /No sprint is ready|No active run|No previous run/);
  assert.match(html, /30 Nov 12:25, 13 days ago/);
  assert.doesNotMatch(html, /932505|T12:25:20/);
});

test('test_run_live_header__skip_names_ticket', () => {
  assert.equal(skipLabel(fixture()), 'Skip #2408');
  assert.match(runHeaderHtml(fixture(), { now: NOW }), />Skip #2408</);
});

test('test_run_live_header__run_dot_only_when_running', () => {
  assert.equal(runDotVisible({ sprints: [{ label: 'sprint-1' }] }), true);
  assert.equal(runDotVisible({ sprints: [] }), false);
  assert.equal(runDotVisible({}), false);
  assert.equal(runDotVisible(null), false);
});
