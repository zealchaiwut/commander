import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import path from 'node:path';
const require = createRequire(import.meta.url);
const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../..');
const api = require(path.join(ROOT, 'apps/dashboard/static/mobile-dispatch.js'));

test('body carries mode + signoff', () => {
  assert.deepEqual(api.buildBody('o/r', 'once', true).mode, 'once');
  assert.equal(api.buildBody('o/r', 'x', true).mode, 'overnight');
  assert.equal(api.buildBody('o/r', 'overnight', true).signoff, true);
});
test('queued message names running sprint', () => {
  assert.equal(api.resultMessage({ status: 'queued', queued_after: 'sprint-1047' }, 'sprint-1048'), 'Queued after Sprint 1047');
  assert.equal(api.resultMessage({ status: 'started' }, 'sprint-1048'), 'Sprint 1048 started');
});
test('raw HTTP/409 text never reaches the user', () => {
  for (const d of ['409 Conflict', 'HTTP 500', 'sprint conflict', '{"x":1}']) {
    assert.ok(!/409|HTTP|conflict/i.test(api.humanError(d)));
  }
  assert.equal(api.humanError('Pick a mode first.'), 'Pick a mode first.');
});
test('sheet defaults: Overnight selected, sign-off toggle present', () => {
  const html = api.sheetHtml ? String(api.sheetHtml({ sprint: 'sprint-1048' }, { mode: 'overnight', signoff: false, pf: null, status: {}, running: null, ctx: { sprint: 'sprint-1048' } })) : '';
  assert.match(html, /Merge into develop when green/);
  assert.match(html, /Also sign off UAT without me/);
  assert.doesNotMatch(html, /name="mds-signoff" checked/);
  assert.match(html, /Overnight/); assert.match(html, /Run once/);
});
