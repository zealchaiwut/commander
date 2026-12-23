// Behavioral tests for issue #2497 (collapsed Plan sprint rows).
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  planPrimaryActionFor, planCanDeleteDraft, planCommandFor, planProgress, planSprintRowHtml,
} from '../../apps/dashboard/static/src/sprint-board/plan-rows.js';

test('state -> primary action mapping', () => {
  assert.equal(planPrimaryActionFor('running'), 'view-run');
  assert.equal(planPrimaryActionFor('ready'), 'run');
  assert.equal(planPrimaryActionFor('done'), null);
});

test('progress comes from live API values, not hardcoded', () => {
  assert.deepEqual(planProgress({ done_count: 3, failed_count: 1, skipped_count: 0, total_count: 9 }, 5), { done: 4, total: 9 });
  assert.deepEqual(planProgress({ done_count: 11, total_count: 23 }, 5), { done: 11, total: 23 });
  const html = planSprintRowHtml('sprint-9', { state: 'running', display: 'Sprint 9', ticketCount: 23,
    live: { done_count: 11, total_count: 23 }, canDelete: false });
  assert.match(html, />11\/23</);
  assert.doesNotMatch(html, /7\/17/);
});

const buttonsOutsideMenu = (html) => {
  const outside = html.replace(/<div class="plan-row-menu"[\s\S]*?<\/div>\s*<\/div>\s*$/, '');
  return [...outside.matchAll(/<button[^>]*>([\s\S]*?)<\/button>/g)].map((m) => m[0]);
};

test('running row: one primary action View run, plus ⋯ trigger only', () => {
  const html = planSprintRowHtml('sprint-9', { state: 'running', display: 'Sprint 9', ticketCount: 3, live: null, canDelete: false });
  assert.match(html, /data-ref="plan\.sprint-row-running"/);
  assert.doesNotMatch(html, /plan\.sprint-row-ready/);
  // #2930 adds a ticket-list expander toggle; it is not an action, so leave it out of the count.
  const btns = buttonsOutsideMenu(html).filter((b) => !b.includes('data-expand-toggle'));
  assert.equal(btns.length, 2);
  assert.equal(btns.filter((b) => b.includes('data-action=')).length, 1);
  assert.match(btns[0], /View run/);
  assert.match(btns[1], /aria-label="Sprint 9 actions"/);
  assert.ok(!btns.some((b) => /Run<|Preflight|Reconcile|Delete/.test(b.replace('View run', ''))));
});

test('ready row: one primary Run, no View run', () => {
  const html = planSprintRowHtml('sprint-9', { state: 'ready', display: 'Sprint 9', ticketCount: 1, live: null, canDelete: true });
  assert.match(html, /data-ref="plan\.sprint-row-ready"/);
  const btns = buttonsOutsideMenu(html);
  assert.equal(btns.length, 2);
  assert.match(btns[0], /Run/);
  assert.doesNotMatch(html, /View run/);
  assert.match(btns[0], /smgmtRunSprint\('sprint-9'\)/);
});

test('menu items; delete disabled for non-draft', () => {
  for (const [canDelete, expectDisabled] of [[true, false], [false, true]]) {
    const html = planSprintRowHtml('s-1', { state: 'ready', display: 'S1', ticketCount: 0, live: null, canDelete });
    assert.match(html, /data-ref="plan\.sprint-actions-menu"/);
    for (const t of ['Edit sprint', 'Move tickets to backlog', 'Preflight', 'Reconcile', 'Copy dispatch command', 'Copy overnight command', 'Delete empty sprint']) {
      assert.ok(html.includes(`>${t}</button>`), t);
    }
    const del = html.match(/<button[^>]*data-menu-action="delete"[^>]*>/)[0];
    assert.equal(/disabled/.test(del), expectDisabled);
    if (expectDisabled) assert.match(del, /title="[^"]+"/);
  }
});

test('draft-only deletion + command strings per label', () => {
  assert.equal(planCanDeleteDraft('draft'), true);
  assert.equal(planCanDeleteDraft('running'), false);
  const d = planCommandFor('dispatch', 'sprint-5', 'o/r', 'http://h');
  const o = planCommandFor('overnight', 'sprint-5', 'o/r', 'http://h');
  assert.match(d, /\/api\/sprints\/sprint-5\/dispatch/);
  assert.match(o, /\/api\/sprints\/sprint-5\/overnight/);
  assert.match(d, /"repo":"o\/r"/);
});
