import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import { renderFirstView } from '../../apps/dashboard/static/src/shell/router.js';

test('test_honour_view_first_paint__run_first_render_never_plan', () => {
  const calls = [];
  renderFirstView('?view=run', v => calls.push(v), null);
  assert.deepEqual(calls, ['running']);
  assert.ok(!calls.includes('board'), 'Plan never rendered');
});

function runBootstrap(storage, dark) {
  const html = fs.readFileSync('apps/dashboard/static/project.html', 'utf8');
  const head = html.slice(0, html.indexOf('</head>'));
  const m = head.match(/<script>([\s\S]*?)<\/script>/);
  const attrs = {};
  const ctx = {
    window: { location: { pathname: '/project/x' }, matchMedia: () => ({ matches: dark }) },
    localStorage: { getItem: k => (k in storage ? storage[k] : null) },
    document: { documentElement: { setAttribute: (k, v) => { attrs[k] = v; } } },
  };
  ctx.window.localStorage = ctx.localStorage;
  vm.runInNewContext(m[1], ctx);
  return attrs;
}

test('test_honour_view_first_paint__always_light_even_with_saved_dark', () => {
  // one light theme everywhere (#3059)
  assert.equal(runBootstrap({ 'settings:x:theme': 'dark' }, false)['data-theme'], 'light');
  assert.equal(runBootstrap({ theme: 'dark' }, false)['data-theme'], 'light');
  assert.equal(runBootstrap({}, true)['data-theme'], 'light');
});
