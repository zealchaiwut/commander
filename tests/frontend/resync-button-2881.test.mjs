import test from 'node:test';
import assert from 'node:assert/strict';
import { runResync, lastSyncedText, renderSyncedLine, isStale, initResync } from '../../apps/dashboard/static/src/shell/resync.js';

const mkBtn = () => ({ disabled: false, textContent: 'Resync from GitHub', _a: {},
  setAttribute(k, v) { this._a[k] = v; }, removeAttribute(k) { delete this._a[k]; }, addEventListener(e, f) { this.click = f; } });
const resp = (status, body, headers = {}) => ({ ok: status < 300, status, json: async () => body, headers: { get: (k) => headers[k] } });

test('disabled + Syncing while running, restored after; toast + reload on success', async () => {
  const btn = mkBtn(); const urls = []; const toasts = []; let reloaded = 0; let during;
  const fetchFn = async (u, o) => { urls.push([u, o]); during = [btn.disabled, btn.textContent]; return resp(200, { added: 2, changed: 1, removed: 0, last_synced_at: 'x' }); };
  const ok = await runResync({ project: 'o/r', button: btn, fetchFn, toast: (m) => toasts.push(m), reload: async () => { reloaded++; } });
  assert.ok(ok);
  assert.deepEqual(during, [true, 'Syncing']);
  assert.equal(urls[0][0], '/api/mirror/resync?project=o%2Fr');
  assert.equal(urls[0][1].method, 'POST');
  assert.ok(urls[0][1].headers['X-Commander-Client']);
  assert.deepEqual(toasts, ['Synced 3 changes']);
  assert.equal(reloaded, 1);
  assert.equal(btn.disabled, false); assert.equal(btn.textContent, 'Resync from GitHub');
});

test('failure shows reason and does not reload', async () => {
  const btn = mkBtn(); const toasts = []; let reloaded = 0;
  await runResync({ project: 'p', button: btn, fetchFn: async () => resp(502, { detail: 'GitHub sync failed: boom' }), toast: (m) => toasts.push(m), reload: async () => { reloaded++; } });
  assert.match(toasts[0], /boom/); assert.equal(reloaded, 0); assert.equal(btn.disabled, false);
});

test('429 without detail shows Retry-After', async () => {
  const btn = mkBtn(); const toasts = [];
  await runResync({ project: 'p', button: btn, fetchFn: async () => resp(429, null, { 'Retry-After': '7' }), toast: (m) => toasts.push(m) });
  assert.match(toasts[0], /7s/);
});

test('second press while running does not fetch again', async () => {
  const btn = mkBtn(); let n = 0; let release;
  const gate = new Promise((r) => { release = r; });
  const fetchFn = async () => { n++; await gate; return resp(200, { added: 0, changed: 0, removed: 0 }); };
  const p1 = runResync({ project: 'p', button: btn, fetchFn, toast() {} });
  const second = await runResync({ project: 'p', button: btn, fetchFn, toast() {} });
  release(); await p1;
  assert.equal(second, false); assert.equal(n, 1);
});

test('last synced line text, stale after 5 minutes', () => {
  const now = Date.parse('2026-01-01T00:10:00Z');
  assert.equal(lastSyncedText('2026-01-01T00:08:00Z', now), 'Last synced 2 min ago');
  assert.equal(isStale('2026-01-01T00:06:00Z', now), false);
  assert.equal(isStale('2026-01-01T00:04:00Z', now), true);
  const el = { textContent: '', hidden: true, classList: { toggle(c, v) { this[c] = v; } } };
  renderSyncedLine(el, '2026-01-01T00:04:00Z', now);
  assert.equal(el.classList['is-stale'], true);
});

test('line updates on 30s tick', () => {
  let t = Date.parse('2026-01-01T00:00:00Z'); let tick;
  const el = { textContent: '', hidden: true, classList: { toggle() {} } };
  const ctl = initResync({ button: mkBtn(), line: el, getProject: () => 'p', fetchFn: null, toast() {}, setIntervalFn: (f, ms) => { assert.equal(ms, 30000); tick = f; return 0; }, clock: () => t });
  ctl.setSynced('2026-01-01T00:00:00Z');
  assert.equal(el.textContent, 'Last synced just now');
  t += 120000; tick();
  assert.equal(el.textContent, 'Last synced 2 min ago');
  ctl.stop();
});
