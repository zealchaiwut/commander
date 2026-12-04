/** Issue #2412: bulk-create SSE client timeout watchdog + visible retry. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  createSseWatchdog, showSseTimeoutError, BC_SSE_TIMEOUT_MESSAGE,
} from '../../apps/dashboard/static/src/bulk-create/sse-watchdog.js';

function fakeTimers() {
  const t = { pending: null, cleared: 0 };
  t.setTimeout = (fn, ms) => { t.pending = { fn, ms }; return t.pending; };
  t.clearTimeout = () => { t.cleared++; t.pending = null; };
  return t;
}

test('fires onTimeout when no frame arrives', () => {
  const t = fakeTimers();
  let fired = 0;
  createSseWatchdog(1000, () => fired++, t);
  assert.equal(t.pending.ms, 1000);
  t.pending.fn();
  assert.equal(fired, 1);
});

test('touch re-arms; stop prevents firing', () => {
  const t = fakeTimers();
  let fired = 0;
  const wd = createSseWatchdog(1000, () => fired++, t);
  wd.touch(5000);
  assert.equal(t.pending.ms, 5000);
  const cb = t.pending.fn;
  wd.stop();
  cb();
  assert.equal(fired, 0);
});

test('showSseTimeoutError renders message and Retry calls back', () => {
  const kids = [];
  const mk = () => ({
    listeners: {}, classes: new Set(['hidden']),
    addEventListener(n, f) { this.listeners[n] = f; },
  });
  const host = {
    innerHTML: 'x', attrs: {}, classList: {
      remove: (c) => host._c.delete(c), add: (c) => host._c.add(c),
    }, _c: new Set(['hidden']),
    setAttribute(k, v) { this.attrs[k] = v; },
    appendChild: (c) => kids.push(c),
  };
  const doc = { createElement: () => mk() };
  let retried = 0;
  const btn = showSseTimeoutError(host, () => retried++, doc);
  assert.ok(!host._c.has('hidden'), 'host visible');
  assert.equal(host.attrs.role, 'alert');
  assert.match(kids[0].textContent, new RegExp(BC_SSE_TIMEOUT_MESSAGE.slice(0, 20)));
  assert.equal(btn.textContent, 'Retry');
  btn.listeners.click();
  assert.equal(retried, 1);
  assert.ok(host._c.has('hidden'));
});
