/** Issue #2847 (UX-B7): contrast, min font size, skeleton loading, close+Undo. */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const STATIC = path.resolve('apps/dashboard/static');
const tokens = fs.readFileSync(path.join(STATIC, 'css/tokens.css'), 'utf8');

function lum(hex) {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
const light = tokens.split(/\[data-theme|\.dark|@media \(prefers-color-scheme/)[0];
const tok = (n) => new RegExp(`${n}:\\s*(#[0-9a-fA-F]{6})`).exec(light)[1];

test('test_readability__contrast_pairs_at_least_4_5', () => {
  const white = '#ffffff';
  const pairs = [
    ['--color-text-muted', white], ['--color-text-sub', white], ['--color-green', white],
    ['--color-amber', white], ['--color-red', white], ['--color-blue', white],
    ['--color-green', tok('--color-green-bg')], ['--color-amber', tok('--color-amber-bg')],
    ['--color-red', tok('--color-red-bg')], ['--color-blue', tok('--color-blue-bg')],
    ['--color-text-sub', '#f3f4f6'], ['--color-amber', '#f3f4f6'],
  ];
  for (const [fg, bg] of pairs) {
    const r = ratio(tok(fg), bg);
    assert.ok(r >= 4.5, `${fg} ${tok(fg)} on ${bg} = ${r.toFixed(2)}`);
  }
});

test('test_readability__no_font_size_below_12px', () => {
  const offenders = [];
  const walk = (d) => fs.readdirSync(d, { withFileTypes: true }).forEach((e) => {
    const p = path.join(d, e.name);
    if (e.isDirectory()) { if (e.name !== 'dist' && e.name !== 'node_modules') walk(p); return; }
    if (!/\.(css|html)$/.test(e.name)) return;
    const t = fs.readFileSync(p, 'utf8');
    for (const m of t.matchAll(/font-size:\s*(\d+(?:\.\d+)?)px/g)) if (parseFloat(m[1]) < 12) offenders.push(`${e.name}:${m[0]}`);
  });
  walk(STATIC);
  assert.deepEqual(offenders, []);
  assert.match(tokens, /--font-size-sm:\s*12px/);
  // 2xs/xs/md are aliases of the single 12px step (token layer collapse).
  for (const n of ['2xs', 'xs', 'md']) assert.match(tokens, new RegExp(`--font-size-${n}:\\s*var\\(--font-size-sm\\)`));
});

test('test_readability__plan_skeleton_while_loading', async () => {
  const listEl = { innerHTML: '', classList: { add() {}, remove() {}, toggle() {} }, style: {} };
  globalThis.window = globalThis; globalThis._cachedFullRepo = { p: 'o/r' }; globalThis._slug = 'p'; globalThis._smgmtFinishCards = {};
  globalThis.document = { getElementById: (id) => (id === 'smgmt-sprint-list' ? listEl : null),
    querySelectorAll: () => [], querySelector: () => null, addEventListener() {} };
  globalThis.fetch = () => new Promise(() => {});
  const { loadSprintMgmt } = await import('../../apps/dashboard/static/src/sprint-board/board-render.js');
  loadSprintMgmt(false);
  await new Promise((r) => setImmediate(r));
  assert.match(listEl.innerHTML, /skel/);
  assert.doesNotMatch(listEl.innerHTML, /No sprints yet/);
  assert.doesNotMatch(listEl.innerHTML, /Loading sprints…/);
});

test('test_readability__close_shows_undo_toast_and_undo_restores', async () => {
  const { closeIssueWithUndo } = await import('../../apps/dashboard/static/src/issues/row-actions.js');
  const calls = []; const toasts = []; const events = [];
  const fetchFn = async (u, o) => { calls.push([u, o.method]); return { ok: true }; };
  const showToast = (msg, kind, action, opts) => toasts.push({ msg, kind, action, opts });
  const ok = await closeIssueWithUndo({ num: 7, repo: 'o/r', fetchFn, showToast,
    onClosed: () => events.push('closed'), onRestored: () => events.push('restored') });
  assert.equal(ok, true);
  assert.deepEqual(calls[0], ['/api/issues/7/close?repo=o%2Fr', 'POST']);
  assert.equal(toasts[0].action.label, 'Undo');
  assert.equal(toasts[0].opts.duration, 8000);
  await toasts[0].action.handler();
  assert.deepEqual(calls[1], ['/api/issues/7/reopen?repo=o%2Fr', 'POST']);
  assert.deepEqual(events, ['closed', 'restored']);
});

test('test_readability__close_failure_no_undo', async () => {
  const { closeIssueWithUndo } = await import('../../apps/dashboard/static/src/issues/row-actions.js');
  const toasts = [];
  const ok = await closeIssueWithUndo({ num: 1, repo: 'o/r', fetchFn: async () => ({ ok: false, status: 500 }),
    showToast: (m, k, a) => toasts.push({ m, k, a }) });
  assert.equal(ok, false);
  assert.equal(toasts[0].k, 'error');
  assert.equal(toasts[0].a, undefined);
});
