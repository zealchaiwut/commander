import test from 'node:test';
import assert from 'node:assert/strict';
import { CACHE_KEYS, cacheWrite, renderFromCache, refreshShell, createHealthTracker }
  from '../../apps/dashboard/static/src/shell/shell-cache.js';

function mem() {
  const m = new Map();
  return { getItem: k => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: k => m.delete(k) };
}
function fakeDom() {
  const dom = { sidebar: null, header: null, calls: 0 };
  dom.render = {
    sidebar: p => { dom.sidebar = JSON.stringify(p); dom.calls++; },
    header: h => { dom.header = JSON.stringify(h); dom.calls++; },
    tabs: () => { dom.calls++; },
  };
  return dom;
}

test('test_shell_never_blanks__sidebar_unchanged_on_failed_refresh', async () => {
  const storage = mem();
  const projects = [{ slug: 'a' }, { slug: 'b' }];
  cacheWrite(CACHE_KEYS.sidebar, projects, 1000, storage);
  const dom = fakeDom();
  renderFromCache(dom.render, storage);
  const before = dom.sidebar, callsBefore = dom.calls;
  const ok = await refreshShell({ fetchHome: async () => { throw new Error('down'); }, slug: 'a', render: dom.render, storage, now: 5000 });
  assert.equal(ok, false);
  assert.equal(dom.sidebar, before);
  assert.equal(dom.calls, callsBefore);
  assert.ok(storage.getItem(CACHE_KEYS.sidebar), 'cache kept');
});

test('test_shell_never_blanks__offline_only_after_two_failures', () => {
  const seen = [];
  const h = createHealthTracker(s => seen.push(s));
  h.report(true);
  h.report(false);
  assert.deepEqual(seen, [true], 'one failure shows nothing');
  h.report(false);
  assert.deepEqual(seen, [true, false], 'second consecutive failure -> offline');
  h.report(true);
  assert.deepEqual(seen, [true, false, true]);
  assert.equal(h.failures, 0, 'success resets counter');
  h.report(false);
  assert.deepEqual(seen, [true, false, true], 'single failure after reset does nothing');
});

test('test_shell_never_blanks__first_render_before_network', async () => {
  const storage = mem();
  cacheWrite(CACHE_KEYS.sidebar, [{ slug: 'a' }], 1, storage);
  cacheWrite(CACHE_KEYS.header, { slug: 'a' }, 1, storage);
  const dom = fakeDom();
  let resolveFetch;
  const pending = new Promise(r => { resolveFetch = r; });
  const p = refreshShell({ fetchHome: () => pending, slug: 'a', render: dom.render, storage });
  // network unresolved; render from cache now
  assert.equal(renderFromCache(dom.render, storage), true);
  assert.ok(dom.sidebar && dom.header, 'rendered before fetch resolved');
  const snapshot = dom.sidebar;
  resolveFetch({ projects: [{ slug: 'a' }, { slug: 'c' }] });
  assert.equal(await p, true);
  assert.notEqual(dom.sidebar, snapshot, 'updated in place after network');
});
