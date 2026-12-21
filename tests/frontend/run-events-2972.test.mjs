// Behavioral tests for issue #2972: one-line run event rows with expandable details.
import test from 'node:test';
import assert from 'node:assert/strict';
import { eventRowHtml, eventsHtml, eventReason, eventTicket, runLogEventsInit, runLogEventsUpdate, runLogEventsStop }
  from '../../apps/dashboard/static/src/run/run-log-events.js';

const long = 'x'.repeat(300);
const multi = '#42 first line\n\nsecond paragraph\nthird';
const ev = { type: 'failure', at: '2026-01-01T10:00:00Z', message: multi };

test('collapsed row: one line, time · type · ticket · reason, no raw paragraphs', () => {
  const h = eventRowHtml(ev, false);
  assert.match(h, /run-ev-time/); assert.match(h, /run-ev-type/);
  assert.match(h, /#42/); assert.match(h, /first line/);
  assert.ok(!h.replace(/<[^>]*>/g, '').includes('second paragraph')); // visible text only
  assert.ok(!h.includes('run-ev-raw'));
  assert.match(h, /white-space:nowrap/);
  assert.ok((h.match(/·/g) || []).length === 3);
});
test('reason truncated with ellipsis, single line', () => {
  const r = eventReason({ type: 'failure', at: 'x', message: long });
  assert.ok(r.length <= 120 && r.endsWith('…') && !r.includes('\n'));
  assert.match(eventRowHtml({ type: 'failure', at: 'x', message: long }, false), /text-overflow:ellipsis/);
});
test('details control present, a focusable button', () => {
  const h = eventRowHtml(ev, false);
  assert.match(h, /<button type="button"[^>]*run-ev-toggle[^>]*aria-expanded="false"|<button type="button"[^>]*aria-expanded="false"[^>]*run-ev-toggle/);
  assert.match(h, />details<\/button>/);
});
test('expanded shows full raw text, pre-wrap, line breaks kept, escaped', () => {
  const h = eventRowHtml({ ...ev, message: multi + '<b>' }, true);
  assert.match(h, /run-ev-raw/); assert.match(h, /pre-wrap/);
  assert.ok(h.includes('second paragraph\nthird'));
  assert.ok(h.includes('&lt;b&gt;'));
  assert.match(h, /aria-expanded="true"/);
});
test('no raw text: no details control', () => {
  const h = eventRowHtml({ type: 'dispatched', at: '2026-01-01T10:00:00Z', message: '' }, false);
  assert.ok(!h.includes('run-ev-toggle'));
});
test('missing ticket renders cleanly with no placeholder', () => {
  assert.equal(eventTicket({ type: 'failure', message: 'no ticket' }), null);
  const h = eventRowHtml({ type: 'failure', at: 'x', message: 'no ticket' }, false);
  assert.doesNotMatch(h, /run-ev-ticket/);
  assert.doesNotMatch(h, /·—·|>—</);
});
test('click on details toggles expand then collapse (through the real handler)', async () => {
  let listener, html = '';
  const mount = { get firstChild() { return html ? {} : null; }, set innerHTML(v) { html = v; }, get innerHTML() { return html; },
    querySelectorAll: () => [] };
  const doc = { addEventListener: (n, f) => { if (n === 'click') listener = f; },
    getElementById: (id) => (id === 'run-events-mount' ? mount : null) };
  globalThis.document = doc;
  const f = async (url) => ({ ok: true, json: async () => (String(url).endsWith('/events') ? { events: [ev] } : { run_id: 'r1', status: 'done' }) });
  runLogEventsInit(doc);
  await runLogEventsUpdate({ dispatch: { run_id: 'r1' } }, f);
  assert.match(html, /run-ev-toggle/);
  assert.ok(!html.includes('run-ev-raw'));
  const key = /data-ev-key="([^"]*)"/.exec(html)[1].replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
  const click = () => listener({ target: { closest: (s) => (s === '.run-ev-toggle' ? { dataset: { evKey: key } } : null) } });
  click();
  assert.match(html, /run-ev-raw/);
  assert.ok(html.includes('second paragraph'));
  click();
  assert.ok(!html.includes('run-ev-raw'));
  runLogEventsStop();
});
