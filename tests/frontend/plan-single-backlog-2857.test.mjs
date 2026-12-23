// Behavioral tests for issue #2857 (Plan: one backlog panel with all tools).
import test from 'node:test';
import assert from 'node:assert/strict';
import { planBacklogPanelHtml, planBacklogRender, planBacklogInit } from '../../apps/dashboard/static/src/sprint-board/plan-backlog.js';

const tickets = [
  { number: 1, title: 'a', labels: [{ name: 'size-S' }], milestone: { title: 'M1' } },
  { number: 2, title: 'b', labels: [], milestone: { title: 'M2' } },
];
const state = { tickets, search: '', filter: 'all', milestone: '', repo: 'o/r' };

test('test_single_backlog__plan_renders_exactly_one_panel', () => {
  const mount = { innerHTML: '', querySelector(sel) { return /plan\.backlog-panel/.test(sel) && this.innerHTML ? {} : null; }, querySelectorAll: () => [] };
  globalThis.document = { getElementById: (id) => (id === 'plan-backlog-mount' ? mount : null) };
  globalThis._smgmtRepo = () => 'o/r';
  planBacklogRender(tickets);
  planBacklogRender(tickets); // re-render must not duplicate
  assert.equal((mount.innerHTML.match(/data-ref="plan\.backlog-panel"/g) || []).length, 1);
  assert.doesNotMatch(mount.innerHTML, /source for planning/);
  delete globalThis.document;
});

test('test_single_backlog__panel_is_read_only_after_3057', () => {
  const h = planBacklogPanelHtml(state);
  assert.match(h, /data-filter="unestimated"/);
  assert.match(h, /<select class="plan-bl-size"/);
  assert.doesNotMatch(h, /data-bl-action|Estimate unsized|Clean up backlog|plan-bl-ms|Filter by milestone/);
});
