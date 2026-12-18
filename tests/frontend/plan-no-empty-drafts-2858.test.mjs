// Behavioral tests for issue #2858 (Plan: no empty drafts; + New sprint target; What-to-do actionable only).

import test from 'node:test';
import assert from 'node:assert/strict';

if (typeof globalThis.document === 'undefined') {
  globalThis.document = { getElementById: () => null };
}
if (typeof globalThis.window === 'undefined') {
  globalThis.window = globalThis;
}
if (typeof globalThis.localStorage === 'undefined') {
  globalThis.localStorage = { getItem: () => null, setItem: () => {} };
}

const _noop = () => {};
const _noopSet = new Set();
globalThis._smgmtEnsureCapData = _noop;
globalThis._smgmtLoadMiniRail = _noop;
globalThis._smgmtMiniRailRestoreCached = _noop;
globalThis._smgmtRenderAllCapBars = _noop;
globalThis._smgmtUpdateSubnav = _noop;
globalThis._cachedFullRepo = {};
globalThis._estDataCache = {};
globalThis._slug = 'test';
globalThis._smgmtActiveAgentsHtml = _noop;
globalThis._smgmtAgentTagClass = _noop;
globalThis._smgmtApplySort = _noop;
globalThis._smgmtBulkEstimate = _noop;
globalThis._smgmtBySprint = {};
globalThis._smgmtCancelBannerHtml = () => '';
globalThis._smgmtCapacityInputHtml = () => '';
globalThis._smgmtCheckEstimatorHealth = _noop;
globalThis._smgmtCloseIssueOpen = _noop;
globalThis._smgmtConflictsByIssue = {};
globalThis._smgmtCtxMenuOpen = _noop;
globalThis._smgmtDagDataCache = {};
globalThis._smgmtData = {};
globalThis._smgmtDeactivatedLabels = _noopSet;
globalThis._smgmtDepOrderByIssue = {};
globalThis._smgmtEstimateBadgeHtml = () => '';
globalThis._smgmtEstimatorAvailable = false;
globalThis._smgmtFilterApply = _noop;
globalThis._smgmtFinishCards = {};
globalThis._smgmtFinishedLabels = _noopSet;
globalThis._smgmtHasCompletedTickets = _noop;
globalThis._smgmtInitCapacityGauges = _noop;
globalThis._smgmtInjectOutcomeBand = _noop;
globalThis._smgmtIsCancelled = () => false;
globalThis._smgmtKbRestoreFocus = _noop;
globalThis._smgmtLabelColors = {};
globalThis._smgmtLabelFilterToggle = _noop;
globalThis._smgmtLabelFilterToggleExpand = _noop;
globalThis._smgmtLastLabelIssues = {};
globalThis._smgmtLevelsHtml = () => '';
globalThis._smgmtLiveAgentBadgesHtml = () => '';
globalThis._smgmtLiveCache = {};
globalThis._smgmtLiveCacheRepo = null;
globalThis._smgmtLiveLogLinesHtml = () => '';
globalThis._smgmtLivePollRestart = _noop;
globalThis._smgmtLingerRestore = _noop;
globalThis._smgmtLingerStart = _noop;
globalThis._smgmtIsLinger = () => false;
globalThis._smgmtLingerLive = () => null;
globalThis._smgmtNextChildLabel = _noop;
globalThis._smgmtOutcomeCache = {};
globalThis._smgmtOutcomeLogHtml = () => '';
globalThis._smgmtPrimaryRunningLabel = () => null;
globalThis._smgmtReEstimate = _noop;
globalThis._smgmtRepo = () => 'owner/perf-coach';
globalThis._smgmtRiskFlagIconsHtml = () => '';
globalThis._smgmtRowMenuOpen = _noop;
globalThis._smgmtRunningViewUpdate = _noop;
globalThis._smgmtSchedDepHtml = () => '';
globalThis._smgmtSetSprintTokenEl = _noop;
// The behavior under test hinges on this returning state: 'needs_rework',
// matching _smgmtCardHtml's `meta.state === "needs_rework"` branch.
globalThis._smgmtTicketToSprint = {};
globalThis._smgmtUpdateCapacityGauge = _noop;
globalThis._smgmtUpdateCleanupBtn = _noop;
globalThis._smgmtUpdateConflictBadge = _noop;
globalThis._smgmtUpdateDepOrderBadge = _noop;
globalThis._smgmtUpdateEstimateBadge = _noop;
globalThis._smgmtSchedToggleHtml = () => '';
globalThis._smgmtHydrateSchedToggles = _noop;
globalThis._smgmtSelectedIssues = _noopSet;
globalThis._smgmtRowClickSelect = _noop;
globalThis.escHtml = (s) => String(s);
globalThis.sprintLabelDisplay = (s) => String(s);
globalThis.colorizeLogLine = (s) => String(s);
globalThis._smgmtAnySprintRunning = false;
globalThis._smgmtOrderedLabels = [];
globalThis._smgmtRunningLabels = new Set();
globalThis._fmtRunningTime = (secs) => `${Math.round(secs)}s`;
globalThis._fmtStoppedAt = (s) => String(s);

globalThis._smgmtStateMeta = () => ({ state: 'draft', badge: 'DRAFT', badgeCls: '', cardClass: '' });
globalThis._blBacklogAll = [];
globalThis._sizeMinutes = () => 0;
globalThis._smgmtTicketSize = () => 'S';
globalThis.fetch = async () => ({ ok: false, status: 404, json: async () => ({}) });
globalThis._preflightLoadBanners = () => '';
const listEl = { innerHTML: '', childNodes: [], ownerDocument: { createElement: () => ({ childNodes: [], set innerHTML(h) { listEl.innerHTML = h; } }) }, querySelector: () => null, querySelectorAll: () => [] };
globalThis.document = { getElementById: (id) => (id === 'smgmt-sprint-list' ? listEl : null), querySelectorAll: () => [], addEventListener() {} };
const br = await import('../../apps/dashboard/static/src/sprint-board/board-render.js');
const pb = await import('../../apps/dashboard/static/src/sprint-board/plan-backlog.js');

const emptyFixture = {
  sprints: [1, 2, 3], order: ['sprint-1', 'sprint-2', 'sprint-3'], issues: [],
  sprint_plan_states: { 'sprint-1': 'draft', 'sprint-2': 'draft', 'sprint-3': 'draft' },
};

test('test_no_empty_drafts__three_empty_drafts_render_zero_cards_one_new_sprint_target', () => {
  try { br._smgmtRender(emptyFixture); } catch (e) { assert.fail('render threw: ' + e.stack); }
  const h = listEl.innerHTML;
  assert.equal((h.match(/data-ref="plan\.new-sprint"/g) || []).length, 1, h.slice(0, 500));
  assert.doesNotMatch(h, /data-label="sprint-[123]"/);
  assert.doesNotMatch(h, /id="smgmt-card-sprint-[123]"/);
});

test('test_no_empty_drafts__new_sprint_target_markup', () => {
  assert.match(pb.planNewSprintTargetHtml(), /\+ New sprint/);
});

test('test_no_empty_drafts__drop_on_new_sprint_creates_sprint_request', async () => {
  const calls = [];
  const f = async (url, opts) => { calls.push([String(url), opts && opts.method, JSON.parse(opts.body)]); return { ok: true, json: async () => ({}) }; };
  const res = await pb.planDropNewSprint({ issue: 42, labels: ['sprint-1', 'sprint-2', 'sprint-2.1'], fetch: f });
  assert.equal(res.ok, true);
  assert.equal(res.label, 'sprint-3');
  assert.equal(calls.length, 1);
  assert.equal(calls[0][0], '/api/sprint-planning/assign');
  assert.equal(calls[0][1], 'POST');
  assert.deepEqual(calls[0][2], { issue: 42, sprint_label: 'sprint-3' });
});

test('test_no_empty_drafts__drop_failure_reports_error', async () => {
  const f = async () => ({ ok: false, status: 500, json: async () => ({}), text: async () => 'x' });
  const res = await pb.planDropNewSprint({ issue: 1, labels: [], fetch: f });
  assert.equal(res.ok, false);
});

test('test_what_to_do__no_entries_for_empty_or_finished_sprints', () => {
  const data = { sprint_plan_states: { 'sprint-1': 'draft', 'sprint-2': 'draft' }, finished_sprints: ['sprint-2'] };
  const bySprint = { 'sprint-1': [], 'sprint-2': [{ number: 5, title: 't' }] };
  const html = String(br._smgmtFocusGuideHtml(data, ['sprint-1', 'sprint-2'], bySprint));
  assert.doesNotMatch(html, /sprint-1/);
  assert.doesNotMatch(html, /sprint-2/);
});

test('test_what_to_do__actionable_draft_still_listed', () => {
  const data = { sprint_plan_states: { 'sprint-7': 'draft' }, finished_sprints: [] };
  const bySprint = { 'sprint-7': [{ number: 9, title: 't', labels: [] }] };
  const html = String(br._smgmtFocusGuideHtml(data, ['sprint-7'], bySprint));
  assert.match(html, /sprint-7/);
});
