/* Bundle entry point (issue #796).
 *
 * esbuild bundles this into static/dist/bundle.js (IIFE format). The dashboard
 * is served from disk with no build step, so the emitted bundle is committed
 * and loaded directly by project.html.
 *
 * Modules: the log-panel tokenizer (#796) and the sprint-management board
 * (#797 — board render, drag/drop, run-controls, finish modal, rerun modal).
 * Follow-on tickets extract additional self-contained blocks into static/src/
 * and import them here.
 */
import {
  colorizeLogLine,
  escapeLogHtml,
  extractRaw,
  AGENT_NAMES,
} from "./logpanel.js";
import {
  renderProgressActivity,
  updateProgressActivityLog,
  patchProgressActivityInPlace,
  paToggleLog,
  injectProgressActivityCss,
} from "./progress-activity.js";
import {
  mountProgressActivity,
  patchProgressActivity,
  patchProgressActivityStep,
  unmountProgressActivity,
  appendProgressActivityLog,
  getProgressActivityPayload,
  BOARD_OVERLAY_PA_ID,
} from "./progress-host.js";
import {
  switchTab,
  toggleStabDropdown,
  closeAllStabDropdowns,
} from "./shell/tabs.js";
import { loadCommanderFeatures } from "./shell/features.js";
import { parseUrl } from "./shell/url-parser.js";
import { renderFirstView } from "./shell/router.js";
import {
  buildProjectSwitcherOptions,
  navigateToProject,
} from "./shell/project-switcher.js";
import {
  visibilityInterval,
  installVisibilityGuard,
} from "./shell/visibility.js";
import {
  snavNavStatusFetch,
  snavNavStatusCacheClear,
} from "./shell/snav-cache.js";
import {
  getEnvironment,
  getVersion,
  getSettings,
  invalidateSettings,
} from "./api.js";
import {
  GH_AUTH_POLL_INTERVAL_MS,
  startGhAuthPoll,
  stopGhAuthPoll,
} from "./device-login.js";
import {
  sprintCleanupPreview,
  sprintCleanupConfirm,
  testFilesCleanupPreview,
  testFilesCleanupConfirm,
  psStaleBranchesScan,
  psPruneMergedBranches,
  psCleanupLogClear,
  psCleanupModalConfirm,
  _psCleanupModalClose,
  _psCleanupPaneClose,
  _psCleanupPaneConfirm,
} from "./settings/cleanup.js";
import { deployChipHtml, deployDate, confirmThen } from "./deploy/deploy-ui.js";
import { pickRepo, rejectedBlockHtml, draftCheckboxHtml } from "./bulk-create/create-ui.js";
import { shouldShowSuggestion } from "./settings/estimation.js";
import "./sprint-board/index.js";
import { failureDrawerInit } from "./sprint-board/failure-drawer.js";
failureDrawerInit();

// Preserve the historical global API. project.html and run_browser.html call
// these helpers on `window` (see static/AGENTS.md "What NOT to Touch"); the
// bundle keeps that contract intact so the page loads with no ReferenceError.
const root = typeof window !== "undefined" ? window : globalThis;
root.colorizeLogLine = colorizeLogLine;
root.escapeLogHtml = escapeLogHtml;
root.extractRaw = extractRaw;
root.AGENT_NAMES = AGENT_NAMES;

// ProgressActivity component (issue #928)
root.renderProgressActivity = renderProgressActivity;
root.updateProgressActivityLog = updateProgressActivityLog;
root.patchProgressActivityInPlace = patchProgressActivityInPlace;
root.paToggleLog = paToggleLog;
root.mountProgressActivity = mountProgressActivity;
root.patchProgressActivity = patchProgressActivity;
root.patchProgressActivityStep = patchProgressActivityStep;
root.unmountProgressActivity = unmountProgressActivity;
root.appendProgressActivityLog = appendProgressActivityLog;
root.getProgressActivityPayload = getProgressActivityPayload;
root.BOARD_OVERLAY_PA_ID = BOARD_OVERLAY_PA_ID;
injectProgressActivityCss();
root.switchTab = switchTab;
root.toggleStabDropdown = toggleStabDropdown;
root.closeAllStabDropdowns = closeAllStabDropdowns;
root.parseUrl = parseUrl;
root.renderFirstView = renderFirstView;
root.buildProjectSwitcherOptions = buildProjectSwitcherOptions;
root.navigateToProject = navigateToProject;
root.loadCommanderFeatures = loadCommanderFeatures;
root.visibilityInterval = visibilityInterval;
root.snavNavStatusFetch = snavNavStatusFetch;
root.snavNavStatusCacheClear = snavNavStatusCacheClear;
globalThis.switchTab = switchTab;
globalThis.toggleStabDropdown = toggleStabDropdown;
globalThis.closeAllStabDropdowns = closeAllStabDropdowns;
globalThis.parseUrl = parseUrl;
globalThis.buildProjectSwitcherOptions = buildProjectSwitcherOptions;
globalThis.navigateToProject = navigateToProject;
globalThis.loadCommanderFeatures = loadCommanderFeatures;
globalThis.visibilityInterval = visibilityInterval;
globalThis.snavNavStatusFetch = snavNavStatusFetch;
globalThis.snavNavStatusCacheClear = snavNavStatusCacheClear;
installVisibilityGuard();

// Project Settings cleanup (issue #735 / #808)
root.sprintCleanupPreview = sprintCleanupPreview;
root.sprintCleanupConfirm = sprintCleanupConfirm;
root.testFilesCleanupPreview = testFilesCleanupPreview;
root.testFilesCleanupConfirm = testFilesCleanupConfirm;
root.psStaleBranchesScan = psStaleBranchesScan;
root.psPruneMergedBranches = psPruneMergedBranches;
root.psCleanupLogClear = psCleanupLogClear;
root.shouldShowSuggestion = shouldShowSuggestion;
root.bcPickRepo = pickRepo;
root.bcRejectedBlockHtml = rejectedBlockHtml;
root.bcDraftCheckboxHtml = draftCheckboxHtml;
root.deployChipHtml = deployChipHtml;
root.deployDate = deployDate;
root.confirmThen = confirmThen;
root.psCleanupModalConfirm = psCleanupModalConfirm;
root._psCleanupModalClose = _psCleanupModalClose;
root._psCleanupPaneClose = _psCleanupPaneClose;
root._psCleanupPaneConfirm = _psCleanupPaneConfirm;
globalThis.sprintCleanupPreview = sprintCleanupPreview;
globalThis.sprintCleanupConfirm = sprintCleanupConfirm;
globalThis.testFilesCleanupPreview = testFilesCleanupPreview;
globalThis.testFilesCleanupConfirm = testFilesCleanupConfirm;
globalThis.psStaleBranchesScan = psStaleBranchesScan;
globalThis.psPruneMergedBranches = psPruneMergedBranches;
globalThis.psCleanupLogClear = psCleanupLogClear;
globalThis.psCleanupModalConfirm = psCleanupModalConfirm;
globalThis._psCleanupModalClose = _psCleanupModalClose;
globalThis._psCleanupPaneClose = _psCleanupPaneClose;
globalThis._psCleanupPaneConfirm = _psCleanupPaneConfirm;

// Stable-endpoint cache helpers (issue #1779)
root.getEnvironment = getEnvironment;
root.getVersion = getVersion;
root.getSettings = getSettings;
root.invalidateSettings = invalidateSettings;
globalThis.getEnvironment = getEnvironment;
globalThis.getVersion = getVersion;
globalThis.getSettings = getSettings;
globalThis.invalidateSettings = invalidateSettings;

// Device-login poll manager (issue #1779)
root.GH_AUTH_POLL_INTERVAL_MS = GH_AUTH_POLL_INTERVAL_MS;
root.startGhAuthPoll = startGhAuthPoll;
root.stopGhAuthPoll = stopGhAuthPoll;
globalThis.GH_AUTH_POLL_INTERVAL_MS = GH_AUTH_POLL_INTERVAL_MS;
globalThis.startGhAuthPoll = startGhAuthPoll;
globalThis.stopGhAuthPoll = stopGhAuthPoll;

// Failures inbox tab (issue #2020)
import {
  fetchFailures,
  failuresInit,
  failuresCategoryChange,
} from "./failures/failures.js";
root.fetchFailures = fetchFailures;
root.failuresInit = failuresInit;
root.failuresCategoryChange = failuresCategoryChange;
globalThis.fetchFailures = fetchFailures;
globalThis.failuresInit = failuresInit;
globalThis.failuresCategoryChange = failuresCategoryChange;

// Project header + Plan/Run/History/More navigation (issue #2493)
import * as projNav from "./shell/nav.js";
for (const k of ["projNavTop", "syncTopTabs", "setLiveState", "applyFailedBadge", "refreshFailedBadge", "histFilterChange"]) {
  root[k] = projNav[k];
  globalThis[k] = projNav[k];
}

// Shell cache + health tracker (issue #2854)
import * as shellCache from "./shell/shell-cache.js";
import { setLiveState as _setLive } from "./shell/nav.js";
globalThis.commanderShellCache = shellCache;
globalThis.commanderHealth = shellCache.createHealthTracker((ok) => _setLive(ok));

// Resync from GitHub (issue #2881)
import * as resync from "./shell/resync.js";
globalThis.commanderResync = resync;

// Run view live header (issue #2500)
import { getSharedStatusPoller } from "./shell/status-poller.js";
globalThis.commanderStatus = getSharedStatusPoller();
import { runHeaderUpdate, runHeaderInit } from "./run/run-header.js";
globalThis.runHeaderUpdate = runHeaderUpdate;
globalThis.runHeaderInit = runHeaderInit;
runHeaderInit();
import { runTicketsUpdate, runTicketsInit } from "./run/run-tickets.js";
import { apBannerInit } from "./run/autopilot-banner.js";
import { mountNight } from "./autopilot/night.js";
globalThis.apBannerInit = apBannerInit;
globalThis.runTicketsUpdate = runTicketsUpdate;
globalThis.runTicketsInit = runTicketsInit;
runTicketsInit();
apBannerInit();
import { runLogEventsUpdate, runLogEventsStop, runIdleUpdate, runLogEventsInit } from "./run/run-log-events.js";
globalThis.runLogEventsUpdate = runLogEventsUpdate;
globalThis.runLogEventsStop = runLogEventsStop;
globalThis.runIdleUpdate = runIdleUpdate;
runLogEventsInit();
import { baselineChipHtml } from "./run/run-first-paint.js";
globalThis.baselineChipHtml = baselineChipHtml;
import { logViewerInit } from "./run/log-viewer.js";
logViewerInit();

// Run reasoning panel fetch helper (issue #2022)
import { fetchRunReasoning } from "./reasoning.js";
root.fetchRunReasoning = fetchRunReasoning;
globalThis.fetchRunReasoning = fetchRunReasoning;

// Dev Report live auto-refresh (issue #2023)
import {
  startDevReportAutoRefresh,
  REPORT_REFRESH_INTERVAL_MS,
} from "./home/live-refresh.js";
root.startDevReportAutoRefresh = startDevReportAutoRefresh;
root.REPORT_REFRESH_INTERVAL_MS = REPORT_REFRESH_INTERVAL_MS;
globalThis.startDevReportAutoRefresh = startDevReportAutoRefresh;
globalThis.REPORT_REFRESH_INTERVAL_MS = REPORT_REFRESH_INTERVAL_MS;

// Toast + env folder browser, extracted from project.html (issue #2412).
// Inline onclick handlers in the markup resolve these on window.
import { showToast } from "./toast/toast.js";
import * as folderBrowser from "./settings/folder-browser.js";
import * as issueRowActions from "./issues/row-actions.js";
root.showToast = showToast;
root.toggleRowMenu = issueRowActions.toggleRowMenu;
root.closeIssueWithUndo = issueRowActions.closeIssueWithUndo;
for (const k of [
  "openBrowser",
  "closeBrowser",
  "chooseFolder",
  "goUp",
  "_envEnterFolder",
  "_fetchBrowserList",
]) {
  root[k] = folderBrowser[k];
}

// Bulk-create SSE watchdog (issue #2412)
import {
  createSseWatchdog,
  wireBulkStreamWatchdog,
  showSseTimeoutError,
  BC_SSE_FIRST_FRAME_MS,
  BC_SSE_IDLE_MS,
} from "./bulk-create/sse-watchdog.js";
root.createSseWatchdog = createSseWatchdog;
root.wireBulkStreamWatchdog = wireBulkStreamWatchdog;
root.showSseTimeoutError = showSseTimeoutError;
root.BC_SSE_FIRST_FRAME_MS = BC_SSE_FIRST_FRAME_MS;
root.BC_SSE_IDLE_MS = BC_SSE_IDLE_MS;

// Bulk-create SSE connection (issue #2483)
import { connectBulkSse } from "./bulk-create/sse-connect.js";
root.connectBulkSse = connectBulkSse;

import * as _overview from "./overview/needs-attention.js";
globalThis.commanderOverview = _overview;
import { snapshotProgress as _snapshotProgress } from "./shared/sprint-progress.js";
if (typeof window !== "undefined") window.snapshotProgress = _snapshotProgress;
import * as _overviewTable from "./overview/projects-table.js";
globalThis.commanderOverviewTable = _overviewTable;
import * as _overviewEnv from "./overview/environments.js";
globalThis.commanderOverviewEnv = _overviewEnv;

globalThis.commanderAutopilotNight = { mount: (root) => mountNight(root) };
