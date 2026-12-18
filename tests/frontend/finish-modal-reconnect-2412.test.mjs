/**
 * Issue #2412: DOM-harness test for the finish-modal SSE reconnect and
 * exhaustion path. Drives the real finish-modal.js via smgmtFinishSprint's
 * reconnect branch with a fake EventSource and a fake DOM; no network.
 */
import test from 'node:test';
import assert from 'node:assert/strict';

const els = {};
function el(id) {
  if (!els[id]) {
    const cls = new Set(['hidden']);
    els[id] = {
      id, textContent: '', innerHTML: '',
      classList: {
        add: (c) => cls.add(c), remove: (c) => cls.delete(c),
        contains: (c) => cls.has(c),
      },
      setAttribute() {},
    };
  }
  return els[id];
}
globalThis.document = { getElementById: (id) => el(id) };
globalThis.window = globalThis;

const sources = [];
class FakeES {
  constructor(url) { this.url = url; this.closed = false; sources.push(this); }
  close() { this.closed = true; }
}
globalThis.EventSource = FakeES;

const delays = [];
globalThis.setTimeout = (fn, ms) => { delays.push(ms); fn(); return 0; };

globalThis._fsLabel = null;
globalThis._fsPreview = null;
globalThis._setBodyInert = () => {};
globalThis._clearBodyInert = () => {};
globalThis._smgmtRepo = () => 'owner/repo';
globalThis.sprintLabelDisplay = (l) => l;
globalThis.loadSprintMgmt = () => {};
globalThis.renderProgressActivity = (snap) =>
  `<pa status="${snap.status}">${snap.error || ''}</pa>`;
globalThis.patchProgressActivityInPlace = () => false;

const { smgmtFinishSprint } = await import(
  '../../apps/dashboard/static/src/sprint-board/finish-modal.js'
);

function reset() {
  sources.length = 0;
  delays.length = 0;
  for (const k of Object.keys(els)) delete els[k];
  globalThis._fsActiveJob = {
    label: 'sprint-1', owner: 'owner', repoName: 'repo', params: { total: 3 },
    snapshot: { status: 'running', mode: 'bar', done: 0, total: 3, log_tail: [] },
    es: null,
  };
}

test('reconnects with exponential backoff after a stream error', async () => {
  reset();
  await smgmtFinishSprint('sprint-1');
  assert.equal(sources.length, 1);
  sources[0].onerror();
  // setTimeout stub runs the reconnect synchronously
  assert.equal(sources.length, 2, 'a new EventSource was opened');
  assert.ok(sources[0].closed);
  assert.deepEqual(delays, [1000]);
  sources[1].onerror();
  assert.equal(sources.length, 3);
  assert.deepEqual(delays, [1000, 2000]);
});

test('a healthy frame resets the reconnect budget', async () => {
  reset();
  await smgmtFinishSprint('sprint-1');
  sources[0].onerror();
  sources[1].onmessage({ data: JSON.stringify({ status: 'running', done: 1, total: 3 }) });
  sources[1].onerror();
  assert.deepEqual(delays, [1000, 1000]);
});

test('exhausted reconnects surface an error and reveal Retry', async () => {
  reset();
  await smgmtFinishSprint('sprint-1');
  for (let i = 0; i < 5; i++) sources[sources.length - 1].onerror();
  assert.equal(sources.length, 6, 'initial + 5 reconnects');
  assert.deepEqual(delays, [1000, 2000, 4000, 8000, 15000]);
  assert.ok(els['fs-retry-btn'] === undefined || els['fs-retry-btn'].classList.contains('hidden'), 'no error UI before exhaustion');
  sources[sources.length - 1].onerror(); // 6th error: budget exhausted
  assert.equal(sources.length, 6, 'no further reconnect');
  assert.ok(!els['fs-retry-btn'].classList.contains('hidden'), 'Retry button revealed');
  assert.equal(els['fs-cancel-btn'].textContent, 'Close');
});

test('done frame closes the stream without reconnecting', async () => {
  reset();
  await smgmtFinishSprint('sprint-1');
  sources[0].onmessage({ data: JSON.stringify({ status: 'done', done: 3, total: 3 }) });
  assert.ok(sources[0].closed);
  assert.equal(sources.length, 1);
  assert.equal(globalThis._fsActiveJob, null);
});
