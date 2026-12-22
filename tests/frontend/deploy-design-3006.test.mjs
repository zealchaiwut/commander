import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import { deployChipHtml, deployChipState, deployDate, confirmThen } from '../../apps/dashboard/static/src/deploy/deploy-ui.js';
import { fmtDate } from '../../apps/dashboard/static/src/run/run-dates.js';

const html = fs.readFileSync(new URL('../../apps/dashboard/static/project.html', import.meta.url), 'utf8');
function grab(name) {
  const start = html.indexOf('function ' + name + '(');
  assert.ok(start > 0, name + ' missing');
  let i = html.indexOf('{', start), depth = 0;
  for (; i < html.length; i++) {
    if (html[i] === '{') depth++;
    else if (html[i] === '}' && --depth === 0) break;
  }
  return html.slice(start, i + 1);
}
function sandbox(confirmAnswer) {
  const calls = { exec: [], confirms: [] };
  const ctx = {
    calls,
    _deployCards: [{ env: 'UAT', project: 'p', host: 'local', start_stop_supported: true, copy_from_prd_supported: true, branch: 'b' }],
    _deployRunState: {},
    _deployEsc: (s) => String(s),
    _deployBtnDisabled: () => false,
    _deployExecViaStream: (i, action) => calls.exec.push(action),
    _deployExecStop: () => calls.exec.push('stop'),
    window: {
      confirm: (m) => { calls.confirms.push(m); return confirmAnswer; },
      confirmThen, deployChipHtml, deployDate,
    },
  };
  vm.createContext(ctx);
  for (const n of ['deployCardStop', 'deployCardCopyPrdToUat', '_deployActionBtn', '_deployIdleActionsHtml'])
    vm.runInContext(grab(n), ctx);
  return ctx;
}

test('Stop without confirm makes no request', () => {
  const c = sandbox(false);
  vm.runInContext('deployCardStop(0)', c);
  assert.equal(c.calls.confirms.length, 1);
  assert.deepEqual(c.calls.exec, []);
});
test('Stop with confirm runs', () => {
  const c = sandbox(true);
  vm.runInContext('deployCardStop(0)', c);
  assert.deepEqual(c.calls.exec, ['stop']);
});
test('Copy PRD to UAT without confirm makes no request', () => {
  const c = sandbox(false);
  vm.runInContext('deployCardCopyPrdToUat(0)', c);
  assert.equal(c.calls.confirms.length, 1);
  assert.deepEqual(c.calls.exec, []);
});
test('Copy PRD to UAT with confirm runs', () => {
  const c = sandbox(true);
  vm.runInContext('deployCardCopyPrdToUat(0)', c);
  assert.deepEqual(c.calls.exec, ['copy-prd']);
});
test('Deploy is primary; Restart/Stop/Copy are neutral (no danger style)', () => {
  const c = sandbox(true);
  const out = vm.runInContext('_deployIdleActionsHtml(0)', c);
  const btns = out.match(/<button[^>]*>/g);
  const by = (l) => btns.find((b) => b.includes('aria-label="' + l + ' '));
  assert.match(by('Deploy'), /ds-btn--primary/);
  for (const l of ['Restart', 'Stop', 'Copy PRD → UAT']) {
    assert.ok(by(l), l);
    assert.doesNotMatch(by(l), /ds-btn--primary|danger/);
  }
});
test('Chip status states + id wiring', () => {
  assert.equal(deployChipState('running'), 'running');
  assert.equal(deployChipState('live'), 'done');
  assert.equal(deployChipState('failed'), 'failed');
  assert.equal(deployChipState(undefined), 'idle');
  const h = deployChipHtml('running', 'x-1');
  assert.match(h, /id="x-1"/);
  assert.match(h, /running/);
});
test('Dates use shared formatter', () => {
  const ts = '2026-12-01T10:00:00Z';
  assert.equal(deployDate(ts), fmtDate(ts));
  assert.equal(deployDate(null), '—');
});
