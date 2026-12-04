/**
 * Issue #2412: bulk-create watchdog wiring. Runs the real _bcConnectSSE
 * function body taken from project.html inside a vm sandbox with a fake
 * EventSource and fake timers, wired to the real watchdog module.
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import * as wd from '../../apps/dashboard/static/src/bulk-create/sse-watchdog.js';
import { connectBulkSse } from '../../apps/dashboard/static/src/bulk-create/sse-connect.js';

const html = fs.readFileSync(new URL('../../apps/dashboard/static/project.html', import.meta.url), 'utf8');
const start = html.indexOf('function _bcConnectSSE(jobId) {');
assert.ok(start > 0, '_bcConnectSSE present in project.html');
const end = html.indexOf('\n}\n', start) + 3;
const fnSrc = html.slice(start, end);

function makeSandbox() {
  const timers = [];
  const sources = [];
  class FakeES {
    constructor(url) { this.url = url; this.readyState = 1; this.closed = false; this.l = {}; sources.push(this); }
    addEventListener(n, f) { (this.l[n] ||= []).push(f); }
    close() { this.closed = true; }
    emit(n, data) { (this.l[n] || []).forEach((f) => f({ data: JSON.stringify(data) })); }
  }
  const host = {
    innerHTML: '', _c: new Set(['hidden']), children: [], attrs: {},
    classList: { add(c) { host._c.add(c); }, remove(c) { host._c.delete(c); } },
    setAttribute(k, v) { host.attrs[k] = v; }, appendChild(c) { host.children.push(c); },
  };
  const doc = {
    getElementById: (id) => (id === 'bc-attach-banner' ? host : null),
    createElement: () => ({ addEventListener(n, f) { this.click = f; }, textContent: '' }),
  };
  const sb = {
    EventSource: FakeES, document: doc, localStorage: { removeItem() {} },
    _bcEventSource: null, _bcJobState: null, _bcPosting: false, _bcJobId: 'j1',
    _bcRenderStep2() {}, _bcUpdateBadge() {}, _bcStopPostPoll() {}, _bcRecoverFromStaleJob() {},
    _bcPostingComplete: false,
  };
  sb.window = sb;
  sb.setTimeout = (fn, ms) => { const t = { fn, ms }; timers.push(t); return t; };
  sb.clearTimeout = (t) => { t.cleared = true; };
  sb.createSseWatchdog = (ms, cb) => wd.createSseWatchdog(ms, cb, sb);
  sb.wireBulkStreamWatchdog = (es, ctx) => wd.wireBulkStreamWatchdog(es, ctx, sb, doc);
  // The page exposes the #2483 module as window.connectBulkSse; use the real one,
  // handing it the sandbox's fake EventSource.
  sb.connectBulkSse = (jobId, ctx) => connectBulkSse(jobId, ctx, sb.EventSource);
  sb.BC_SSE_FIRST_FRAME_MS = wd.BC_SSE_FIRST_FRAME_MS;
  sb.BC_SSE_IDLE_MS = wd.BC_SSE_IDLE_MS;
  sb.showSseTimeoutError = wd.showSseTimeoutError;
  vm.createContext(sb);
  vm.runInContext(fnSrc + '\nthis._bcConnectSSE = _bcConnectSSE;', sb);
  return { sb, timers, sources, host };
}

test('silent stream: timeout closes ES, shows error, Retry reconnects', () => {
  const { sb, timers, sources, host } = makeSandbox();
  sb._bcConnectSSE('j1');
  assert.equal(sources.length, 1);
  assert.equal(timers.at(-1).ms, wd.BC_SSE_FIRST_FRAME_MS);
  timers.at(-1).fn(); // no frame arrived
  assert.ok(sources[0].closed);
  assert.ok(!host._c.has('hidden'), 'error visible');
  assert.equal(host.attrs.role, 'alert');
  host.children[1].click(); // Retry
  assert.equal(sources.length, 2, 'retry opened a new EventSource');
});

test('frames re-arm the idle timer while running; terminal state stops it', () => {
  const { sb, timers, sources } = makeSandbox();
  sb._bcConnectSSE('j1');
  sb._bcJobState = { status: 'running' };
  sources[0].emit('update', { type: 'noop' });
  assert.equal(timers.at(-1).ms, wd.BC_SSE_IDLE_MS);
  sb._bcJobState = { status: 'done' };
  sources[0].emit('update', { type: 'noop' });
  const before = timers.length;
  // stop() cleared the pending timer; firing it must not show an error
  timers.at(-1).fn?.();
  assert.equal(sources[0].closed, false);
  assert.equal(timers.length, before);
});
