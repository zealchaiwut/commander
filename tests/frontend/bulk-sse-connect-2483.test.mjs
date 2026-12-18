/** Issue #2483: behavioral tests for the extracted bulk-create SSE connect. */
import test from 'node:test';
import assert from 'node:assert/strict';
import { connectBulkSse } from '../../apps/dashboard/static/src/bulk-create/sse-connect.js';

class FakeES {
  static last = null;
  constructor(url) { this.url = url; this.l = {}; this.closed = false; this.readyState = 1; FakeES.last = this; }
  addEventListener(n, f) { this.l[n] = f; }
  close() { this.closed = true; }
  emit(n, obj) { this.l[n]({ data: JSON.stringify(obj) }); }
}

function mkCtx(over = {}) {
  const c = {
    es: null, state: null, posting: false, postingComplete: false, jobCleared: 0,
    renders: 0, badges: 0, polls: 0, recovered: 0, retry: null,
  };
  const ctx = {
    getEventSource: () => c.es, setEventSource: (x) => { c.es = x; },
    getJobState: () => c.state, setJobState: (x) => { c.state = x; },
    isPosting: () => c.posting, setPostingComplete: (v) => { c.postingComplete = v; },
    clearJobId: () => { c.jobCleared++; },
    renderStep2: () => { c.renders++; }, updateBadge: () => { c.badges++; },
    stopPostPoll: () => { c.polls++; }, recoverFromStaleJob: () => { c.recovered++; },
    wireWatchdog: (es, retry) => { c.retry = retry; },
    ...over,
  };
  return { c, ctx };
}

test('opens stream URL, closes previous source, wires watchdog', () => {
  const prev = new FakeES('old');
  const { c, ctx } = mkCtx();
  c.es = prev;
  const es = connectBulkSse('j1', ctx, FakeES);
  assert.equal(es.url, '/api/tickets/bulk/j1/stream');
  assert.ok(prev.closed);
  assert.equal(c.es, es);
  c.retry();
  assert.equal(FakeES.last.url, '/api/tickets/bulk/j1/stream');
  assert.notEqual(FakeES.last, es);
});

test('snapshot sets state and renders; malformed frame ignored', () => {
  const { c, ctx } = mkCtx();
  const es = connectBulkSse('j', ctx, FakeES);
  es.emit('snapshot', { status: 'running', tickets: [] });
  assert.equal(c.state.status, 'running');
  assert.equal(c.renders, 1);
  es.l.snapshot({ data: '{bad' });
  assert.equal(c.renders, 1);
});

test('ticket_update and drafts_ready update state', () => {
  const { c, ctx } = mkCtx();
  const es = connectBulkSse('j', ctx, FakeES);
  es.emit('snapshot', { status: 'running', tickets: [{}, {}] });
  es.emit('update', { type: 'ticket_update', ticket: { index: 1, title: 'x' } });
  assert.equal(c.state.tickets[1].title, 'x');
  es.emit('update', { type: 'job_drafts_ready' });
  assert.equal(c.state.status, 'drafts_ready');
});

test('job_done while not posting clears job id; while posting keeps it', () => {
  let r = mkCtx();
  let es = connectBulkSse('j', r.ctx, FakeES);
  es.emit('snapshot', { status: 'running', tickets: [] });
  es.emit('update', { type: 'job_done' });
  assert.equal(r.c.state.status, 'done');
  assert.ok(es.closed);
  assert.equal(r.c.es, null);
  assert.equal(r.c.jobCleared, 1);
  assert.equal(r.c.polls, 1);

  r = mkCtx();
  r.c.posting = true;
  es = connectBulkSse('j', r.ctx, FakeES);
  es.emit('snapshot', { status: 'running', tickets: [] });
  es.emit('update', { type: 'job_done' });
  assert.equal(r.c.postingComplete, true);
  assert.equal(r.c.jobCleared, 0);
});

test('onerror: closed with no state recovers; connecting is left alone', () => {
  const { c, ctx } = mkCtx();
  const es = connectBulkSse('j', ctx, FakeES);
  es.readyState = 0;
  es.onerror();
  assert.equal(c.recovered, 0);
  es.readyState = 2;
  es.onerror();
  assert.equal(c.recovered, 1);
  assert.ok(es.closed);
  assert.equal(c.es, null);
});

test('onerror: closed with finished state does not recover', () => {
  const { c, ctx } = mkCtx();
  const es = connectBulkSse('j', ctx, FakeES);
  c.state = { status: 'done', tickets: [] };
  es.readyState = 2;
  es.onerror();
  assert.equal(c.recovered, 0);
});
