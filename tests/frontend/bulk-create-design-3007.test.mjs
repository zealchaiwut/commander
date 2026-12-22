import test from 'node:test';
import assert from 'node:assert/strict';
import { pickRepo, rejectedBlockHtml, draftCheckboxHtml } from '../../apps/dashboard/static/src/bulk-create/create-ui.js';
globalThis.document = { addEventListener() {}, getElementById() { return null; }, querySelectorAll() { return []; } };
globalThis.window = globalThis.window || globalThis;
const { topTabFor } = await import('../../apps/dashboard/static/src/shell/nav.js');

test('AC1: repo preselected to current project', () => {
  assert.equal(pickRepo(['o/alpha', 'o/commander', 'o/zeta'], 'commander'), 'o/commander');
  assert.equal(pickRepo(['o/alpha'], 'missing'), 'o/alpha');
});

test('AC2: drafts have checkboxes; rejected_human in red block', () => {
  assert.match(draftCheckboxHtml(3, true), /type="checkbox"[^>]*" checked/);
  assert.doesNotMatch(draftCheckboxHtml(3, false), /" checked/);
  const job = [
    { index: 0, state: 'draft_ready', title: 'ok' },
    { index: 1, state: 'rejected_human', title: 'Rotate key', human_reason: 'needs console', human_steps: ['Open console'] },
  ];
  const h = rejectedBlockHtml(job);
  assert.match(h, /Needs a human: not ticketed/);
  assert.match(h, /Rotate key/);
  assert.match(h, /Open console/);
  assert.doesNotMatch(h, />ok</);
  assert.equal(rejectedBlockHtml([job[0]]), '');
});

test('AC3: More tab not highlighted on bulk-create', () => {
  assert.equal(topTabFor('bulk-create'), null);
  assert.equal(topTabFor('deploy'), 'more');
});
