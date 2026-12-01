/** Issue #2412: extracted env folder browser; fetch is stubbed (no live HTTP). */
import test from 'node:test';
import assert from 'node:assert/strict';

const els = {};
function el(id) {
  if (!els[id]) {
    const cls = new Set();
    els[id] = { id, value: '', textContent: '', innerHTML: '',
      classList: { add: (c) => cls.add(c), remove: (c) => cls.delete(c), contains: (c) => cls.has(c) } };
  }
  return els[id];
}
globalThis.document = { getElementById: (id) => el(id) };
const urls = [];
let reply = { current: '/Users/z', entries: [{ name: 'dev', path: "/Users/z/d'ev" }] };
globalThis.fetch = async (u) => { urls.push(u); return { json: async () => reply }; };

const fb = await import('../../apps/dashboard/static/src/settings/folder-browser.js');
const flush = () => new Promise((r) => setImmediate(r));

test('openBrowser seeds from input, opens modal, lists and escapes quotes', async () => {
  el('ps-env-path-prd').value = '/Users/z';
  fb.openBrowser('ps-env-path-prd');
  await flush();
  assert.equal(el('envBrowserTitle').textContent, 'Select folder for prd');
  assert.ok(el('envBrowserModal').classList.contains('open'));
  assert.deepEqual(urls, ['/api/fs/list?path=%2FUsers%2Fz']);
  assert.match(el('envBrowserList').innerHTML, /_envEnterFolder\('\/Users\/z\/d\\'ev'\)/);
  assert.match(el('envBrowserList').innerHTML, /goUp\(\)/);
  assert.equal(el('envBrowserSelected').textContent, '/Users/z');
});

test('goUp fetches the parent path; no-op at ~', async () => {
  urls.length = 0;
  reply = { current: '/Users', entries: [] };
  await fb.goUp();
  assert.deepEqual(urls, ['/api/fs/list?path=%2FUsers']);
  assert.match(el('envBrowserList').innerHTML, /No subfolders/);
  reply = { current: '~', entries: [] };
  fb._envEnterFolder('~');
  await flush();
  urls.length = 0;
  fb.goUp();
  assert.deepEqual(urls, []);
});

test('chooseFolder writes the path to the target input and closes', async () => {
  reply = { current: '/Users/z/dev', entries: [] };
  fb.openBrowser('ps-env-path-uat');
  await flush();
  await fb._envEnterFolder('/Users/z/dev');
  fb.chooseFolder();
  assert.equal(el('ps-env-path-uat').value, '/Users/z/dev');
  assert.ok(!el('envBrowserModal').classList.contains('open'));
  assert.equal(fb._getBrowserState().target, null);
});

test('fetch failure is swallowed', async () => {
  globalThis.fetch = async () => { throw new Error('x'); };
  await fb._fetchBrowserList('/x');
});
