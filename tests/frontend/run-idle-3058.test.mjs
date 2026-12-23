// Behavioral tests for issue #3058 (idle Run tab).
import test from 'node:test';
import assert from 'node:assert/strict';
import { idleHtml, runIdleUpdate } from '../../apps/dashboard/static/src/run/run-log-events.js';

function mount() {
  const m = { _h: '', firstChild: null, history: [],
    set innerHTML(v) { this._h = v; this.firstChild = v ? {} : null; this.history.push(v); },
    get innerHTML() { return this._h; },
    querySelector(sel) { return sel === '.run-skeleton' && this._h.includes('run-skeleton') ? {} : null; } };
  globalThis.document = { getElementById: (id) => (id === 'run-idle-mount' ? m : null) };
  return m;
}
const last = { status: 'failed', sprint_label: 'sprint-9', finished_at: new Date().toISOString() };

test('AC1: idle card has last run, Go to Plan, Run Sprint N, no old empty box', () => {
  const h = idleHtml({ last_run: last, next_sprint: { label: 'sprint-12', ticket_count: 3 } });
  assert.match(h, /No sprint is running/);
  assert.match(h, /data-status="failed"/);
  assert.match(h, /sprint-9/);
  assert.match(h, /View in History/);
  assert.match(h, /Go to Plan/);
  assert.match(h, /▶ Run Sprint 12/);
});
test('AC1: Run Sprint hidden when no next sprint; Go to Plan stays', () => {
  const h = idleHtml({ last_run: last, next_sprint: null });
  assert.match(h, /Go to Plan/);
  assert.ok(!/Run Sprint/.test(h));
});
test('AC2: skeleton only while request in flight, removed on empty result', async () => {
  const m = mount();
  let seenDuring = null, release;
  const gate = new Promise((r) => (release = r));
  const f = async () => { seenDuring = m.innerHTML; await gate; return { ok: true, json: async () => ({ last_run: null, next_sprint: null }) }; };
  const p = runIdleUpdate('o/r', f);
  await new Promise((r) => setTimeout(r, 0));
  assert.match(m.innerHTML, /run-skeleton/);
  release(); await p;
  assert.ok(!/skeleton/.test(m.innerHTML));
  assert.match(m.innerHTML, /No sprint is running/);
});
test('AC2: skeleton removed when request fails', async () => {
  const m = mount();
  await runIdleUpdate('o/r', async () => { throw new Error('x'); });
  assert.ok(!/skeleton/.test(m.innerHTML));
});
