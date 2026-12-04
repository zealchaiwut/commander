/** Issue #2412: sign-off fallback notice when /api/environment fails. */
import test from 'node:test';
import assert from 'node:assert/strict';

function mkDom() {
  const byId = {};
  const body = {
    children: [],
    insertBefore(el) {
      this.children.unshift(el);
      byId[el.id] = el;
      el.remove = () => {
        delete byId[el.id];
        this.children = this.children.filter((c) => c !== el);
      };
    },
  };
  globalThis.document = {
    body,
    getElementById: (id) => byId[id] || null,
    createElement: () => ({ setAttribute() {}, style: {}, classList: { add() {} } }),
  };
  globalThis.window = globalThis;
  return byId;
}

const mod = await import('../../apps/dashboard/static/src/shell/features.js');

test('environment fetch failure shows a visible notice (idempotent)', async () => {
  const dom = mkDom();
  globalThis.fetch = async () => { throw new Error('down'); };
  await mod.loadCommanderFeatures();
  assert.ok(dom[mod.FEATURES_NOTICE_ID], 'notice present');
  assert.match(dom[mod.FEATURES_NOTICE_ID].textContent, /unavailable/i);
  await mod.loadCommanderFeatures();
  assert.equal(globalThis.document.body.children.length, 1);
});

test('non-OK response shows notice; recovery removes it', async () => {
  const dom = mkDom();
  globalThis.fetch = async () => ({ ok: false, status: 500 });
  await mod.loadCommanderFeatures();
  assert.ok(dom[mod.FEATURES_NOTICE_ID]);
  globalThis.fetch = async () => ({ ok: true, json: async () => ({ features: { signoff: true } }) });
  await mod.loadCommanderFeatures();
  assert.equal(dom[mod.FEATURES_NOTICE_ID], undefined);
});

test('healthy environment shows no notice', async () => {
  const dom = mkDom();
  globalThis.fetch = async () => ({ ok: true, json: async () => ({ features: { signoff: false } }) });
  await mod.loadCommanderFeatures();
  assert.equal(dom[mod.FEATURES_NOTICE_ID], undefined);
});
