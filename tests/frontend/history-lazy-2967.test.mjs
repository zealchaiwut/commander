// #2967 AC6/AC7 — no history requests until the History tab opens.
import test from 'node:test';
import assert from 'node:assert/strict';

if (typeof globalThis.window === 'undefined') globalThis.window = globalThis;
const el = () => ({ addEventListener() {}, setAttribute() {}, getAttribute: () => null, dataset: {}, classList: { toggle() {}, add() {}, remove() {} }, style: {}, innerHTML: '' });
globalThis.document = { getElementById: () => el(), querySelector: () => el(), querySelectorAll: () => [], addEventListener() {} };
globalThis.window.addEventListener = () => {};
const urls = [];
globalThis.fetch = async (u) => { urls.push(String(u)); return { ok: false, json: async () => ({}) }; };
const noop = () => {};
for (const n of ['loadTickets','_smgmtArInit','_smgmtArStartTicker','deployTabDestroy','deployTabInit',
  'projSettingsInit','settingsInitValues','settingsPopulateRepos','globalSettingsLoad','_bcInitTab','_lpRenderBc',
  '_applyDeepLinkSubView','_globalSettingsLinkActive','_histShowLedgerSkeleton'])
  globalThis[n] = noop;
globalThis.loadSprintMgmt = () => Promise.resolve();
globalThis._deepLinkSprintSubView = () => false;
globalThis._smgmtSavedSubView = () => 'board';
globalThis._smgmtShowSubView = noop;
globalThis._histLoadLedger = (...a) => { urls.push('/api/sprints/history (via _histLoadLedger)'); };
globalThis._slug = 'commander';
globalThis._cachedFullRepo = { commander: 'owner/commander' };
globalThis._sprintMgmtLoaded = false;
globalThis._activeTab = 'tickets';
globalThis._arTickerId = null; globalThis._arInterval = 0;
globalThis._smgmtLivePollId = null; globalThis._smgmtLogPollId = null;
globalThis.history = globalThis.window.history = { pushState: noop, replaceState: noop };

const { switchTab } = await import('../../apps/dashboard/static/src/shell/tabs.js');

test('opening Sprint tab (board) makes no history/counts request', async () => {
  switchTab('sprint-mgmt', false);
  await new Promise((r) => setTimeout(r, 20));
  assert.deepEqual(urls.filter((u) => u.includes('/api/sprints/history')), []);
});
