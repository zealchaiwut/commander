// Behavioral tests for issue #2929 (one-line run event rows with expandable details).
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  eventRowHtml, eventsHtml, eventReason, eventTicket, eventKey,
  runLogEventsInit, runLogEventsUpdate,
} from '../../apps/dashboard/static/src/run/run-log-events.js';

const strip = (h) => h.replace(/<[^>]+>/g, '|').split('|').map((s) => s.trim()).filter(Boolean);
const ev = (o) => ({ type: 'failure', at: '2026-01-01T10:20:30', message: '#42 Boom happened\nline2\nline3', ...o });

test('AC1: row has time, type, ticket, reason in order with · separators', () => {
  const h = eventRowHtml(ev(), false);
  const parts = strip(h);
  assert.equal(parts.filter((p) => p === '·').length, 3);
  const iT = h.indexOf('run-ev-time'), iY = h.indexOf('run-ev-type'), iK = h.indexOf('run-ev-ticket'), iR = h.indexOf('run-ev-detail');
  assert.ok(iT < iY && iY < iK && iK < iR);
  assert.match(h, /#42/);
  assert.match(h, /Boom happened/);
});

test('AC2: single line, long reason truncated, no multi-paragraph text in row', () => {
  const long = 'x'.repeat(500);
  const h = eventRowHtml(ev({ message: long }), false);
  const reason = eventReason(ev({ message: long }));
  assert.ok(reason.length <= 120 && reason.endsWith('…'));
  assert.match(h, /white-space:nowrap/);
  assert.match(h, /text-overflow:ellipsis/);
  const span = /run-ev-detail[^>]*>([^<]*)</.exec(h)[1];
  assert.ok(span.length <= 120 && span.endsWith('…'));
  const multi = eventRowHtml(ev(), false);
  assert.ok(!/run-ev-detail[^>]*>[^<]*line2/.test(multi));
  assert.ok(!multi.includes('run-ev-raw'));
});

test('AC3: details control collapsed by default', () => {
  const h = eventRowHtml(ev());
  assert.match(h, /aria-expanded="false"/);
  assert.ok(!h.includes('run-ev-raw'));
});

test('AC4: expanded shows raw text with line breaks preserved; aria-expanded true', () => {
  const h = eventRowHtml(ev(), true);
  assert.match(h, /aria-expanded="true"/);
  assert.match(h, /<pre class="run-ev-raw[^>]*white-space:pre-wrap[^>]*>#42 Boom happened\nline2\nline3<\/pre>/);
});

test('AC7: reason from summary field or first line; no raw hides details; missing ticket', () => {
  assert.equal(eventReason(ev({ summary: 'Short' })), 'Short');
  assert.equal(eventReason(ev()), 'Boom happened');
  const none = eventRowHtml({ type: 'dispatched', at: '2026-01-01T10:00:00', dispatcher: '' , message: '' }, false);
  assert.ok(!none.includes('run-ev-toggle'));
  assert.equal(eventTicket({ type: 'failure', message: 'no ticket' }), null);
  const nh = eventRowHtml(ev({ message: 'no ticket here' }), false);
  assert.doesNotMatch(nh, /run-ev-ticket/);
  assert.doesNotMatch(nh, /·—·|>—</);
});

// ── DOM-driven: click toggling, independence, persistence across refresh ─────
function setupDom() {
  const listeners = {};
  const mount = { innerHTML: '', firstChild: null, querySelectorAll() { return []; } };
  const doc = { addEventListener: (n, f) => { listeners[n] = f; }, getElementById: (id) => (id === 'run-events-mount' ? mount : null), hidden: false };
  globalThis.document = doc;
  return { doc, mount, listeners };
}
const jsonRes = (o) => ({ ok: true, json: async () => o, text: async () => '' });
const clickToggle = (listeners, key) => listeners.click({ target: { closest: (s) => (s === '.run-ev-toggle' ? { dataset: { evKey: key } } : null) } });

test('AC5/6/8/9: toggle independent, persists across poller refresh, no extra polling loop, a11y button', async () => {
  const { doc, mount, listeners } = setupDom();
  const events = [ev({ at: 'A', message: 'one\nraw1' }), ev({ at: 'B', message: 'two\nraw2' })];
  const urls = [];
  const f = async (u) => { urls.push(u); return u.endsWith('/events') ? jsonRes({ events }) : jsonRes({ run_id: 'r1', status: 'done' }); };
  runLogEventsInit(doc);
  await runLogEventsUpdate({ dispatch: { run_id: 'r1' } }, f);
  assert.equal((mount.innerHTML.match(/aria-expanded="false"/g) || []).length, 2);
  assert.match(mount.innerHTML, /<button type="button"[^>]*run-ev-toggle/);

  clickToggle(listeners, eventKey(events[0]));
  assert.equal((mount.innerHTML.match(/run-ev-raw/g) || []).length, 1);
  clickToggle(listeners, eventKey(events[1]));
  assert.equal((mount.innerHTML.match(/run-ev-raw/g) || []).length, 2); // both open
  clickToggle(listeners, eventKey(events[0]));
  assert.equal((mount.innerHTML.match(/run-ev-raw/g) || []).length, 1); // collapse one, other stays

  // new event arrives via poller refresh; open state persists
  events.push(ev({ at: 'C', message: 'three\nraw3' }));
  await runLogEventsUpdate({ dispatch: { run_id: 'r1' } }, f);
  assert.equal((mount.innerHTML.match(/run-ev-raw/g) || []).length, 1);
  assert.match(mount.innerHTML, /raw2/);
  assert.equal((mount.innerHTML.match(/run-ev-item/g) || []).length, 3);
  assert.ok(urls.every((u) => u.startsWith('/api/sprints/dispatch/')));
});

test('empty events list renders placeholder', () => {
  assert.match(eventsHtml([]), /No events yet/);
});
