// Behavioral tests for issue #3054 (Plan layout).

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
let guideHtml = '';
const guideEl = { set innerHTML(v) { guideHtml = v; }, get innerHTML() { return guideHtml; } };
const _gid = globalThis.document.getElementById;
globalThis.document.getElementById = (id) => (id === 'smgmt-focus-guide' ? guideEl : _gid(id));
const br = await import('../../apps/dashboard/static/src/sprint-board/board-render.js');

const empty = { sprints: [], order: [], issues: [], sprint_plan_states: {} };
const drafts = {
  sprints: [1], order: ['sprint-5'], sprint_plan_states: { 'sprint-5': 'draft' },
  issues: [1, 2].map((n) => ({ number: n, title: 't' + n, state: 'open', labels: ['sprint-5', 'backlog'], sprint_label: 'sprint-5' })),
};

test('ac1 draft header: DRAFT count, ticket count, Run overnight right, disabled with tooltip when none ready', () => {
  br._smgmtRender(drafts);
  const h = listEl.innerHTML;
  assert.match(h, /DRAFT · 1/);
  assert.match(h, /2 tickets/);
  const btn = h.match(/<button[^>]*id="plan-run-overnight"[^>]*>/)[0];
  assert.match(btn, /disabled/);
  assert.match(h, /title="No sprint is ready/);
  assert.match(h, /ti-moon/);
  assert.ok(h.indexOf('plan-draft-spacer') < h.indexOf('plan-run-overnight'));
  assert.ok(h.indexOf('plan-run-overnight') < h.indexOf('smgmt-board-section--draft'));
});

test('ac2 what-to-do card renders nothing when no items', () => {
  assert.equal(br._smgmtFocusGuideHtml({ sprint_plan_states: {} }, [], {}), '');
});

const noDrafts = { sprints: [3], order: ['sprint-3'], sprint_plan_states: {}, finished_sprints: ['sprint-3'], merged_sprints: ['sprint-3'], issues: [] };

test('ac3 sprints exist but none draft -> dashed empty card with both lines', () => {
  br._smgmtRender(noDrafts);
  const h = listEl.innerHTML;
  assert.match(h, /No draft sprints\./);
  assert.match(h, /Turn backlog tickets into a sprint with Bulk create\./);
  assert.match(h, /DRAFT · 0/);
});

test('ac3 zero sprints at all (nothing drafted) -> same dashed empty card', () => {
  guideHtml = 'stale';
  br._smgmtRender(empty);
  const h = listEl.innerHTML;
  assert.match(h, /No draft sprints\./);
  assert.match(h, /Turn backlog tickets into a sprint with Bulk create\./);
});

test('ac4 no data -> no guide card and no filler text', () => {
  guideHtml = 'stale';
  br._smgmtRender(noDrafts);
  assert.equal(guideHtml, '');
  assert.doesNotMatch(listEl.innerHTML, /Board is up to date|Create one to start planning|\+ New Sprint/);
});
