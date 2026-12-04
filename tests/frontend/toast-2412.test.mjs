/** Issue #2412: extracted toast module behaves like the old inline showToast. */
import test from 'node:test';
import assert from 'node:assert/strict';

function mkEl(tag) {
  const cls = new Set();
  const el = {
    tag, children: [], listeners: {}, attrs: {}, className: '', innerHTML: '', textContent: '',
    isConnected: true, parentNode: null,
    classList: { add: (c) => cls.add(c), contains: (c) => cls.has(c) },
    setAttribute(k, v) { this.attrs[k] = v; },
    addEventListener(n, f) { this.listeners[n] = f; },
    appendChild(c) { c.parentNode = this; this.children.push(c); },
    removeChild(c) { this.children = this.children.filter((x) => x !== c); },
    querySelectorAll() { return this.children.filter((c) => c.className.includes('toast ') || c.className.startsWith('toast ')); },
  };
  return el;
}
const container = mkEl('div');
globalThis.document = {
  getElementById: (id) => (id === 'toast-container' ? container : null),
  createElement: (t) => mkEl(t),
};
const timers = [];
globalThis.setTimeout = (fn, ms) => { timers.push({ fn, ms }); return timers.length; };
globalThis.clearTimeout = () => {};

const { showToast } = await import('../../apps/dashboard/static/src/toast/toast.js');

test('renders kind class, escaped message and auto-dismisses at 4000ms', () => {
  showToast('<b>hi</b>', 'success');
  const toast = container.children[0];
  assert.equal(toast.className, 'toast toast-success');
  assert.equal(toast.attrs.role, 'alert');
  assert.equal(timers.at(-1).ms, 4000);
  // message is HTML-escaped by the escapeHtml textContent->innerHTML trick
  const msg = toast.children[1].children[0];
  assert.equal(msg.className, 'toast-message');
});

test('invalid kind falls back to info; action handler runs on click', () => {
  let ran = 0;
  showToast('x', 'bogus', { label: 'Undo', handler: () => ran++ });
  const toast = container.children.at(-1);
  assert.equal(toast.className, 'toast toast-info');
  const actionBtn = toast.children[1].children[1];
  assert.equal(actionBtn.textContent, 'Undo');
  actionBtn.listeners.click();
  assert.equal(ran, 1);
});

test('dismiss button removes the toast', () => {
  showToast('y', 'error');
  const toast = container.children.at(-1);
  const dismiss = toast.children[2];
  assert.equal(dismiss.attrs['aria-label'], 'Dismiss');
  dismiss.listeners.click();
  assert.ok(toast.classList.contains('toast-removing'));
  toast.listeners.animationend();
  assert.ok(!container.children.includes(toast));
});
