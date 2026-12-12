/* Plan view auto-refresh guard + in-place patching (issue #2844).
 *
 * The auto-refresh tick must not steal focus or scroll: it is skipped while a
 * text field has focus or the user scrolled within the last 10 s, and a
 * refresh that does run patches changed nodes in place instead of replacing
 * the whole list.
 */

export const PLAN_SCROLL_QUIET_MS = 10000;

let _lastScrollAt = 0;

export function planNoteScroll(now = Date.now()) {
  _lastScrollAt = now;
}

export function planLastScrollAt() {
  return _lastScrollAt;
}

const _TEXT_TAGS = new Set(["INPUT", "TEXTAREA", "SELECT"]);

/** True when `el` is an editable control the user may be typing in. */
export function planIsEditing(el) {
  if (!el) return false;
  if (_TEXT_TAGS.has(el.tagName)) return true;
  return !!el.isContentEditable;
}

/** Pure decision: should this refresh tick be skipped? */
export function planRefreshShouldSkip({ activeElement, lastScrollAt, now }) {
  if (planIsEditing(activeElement)) return true;
  return (now - (lastScrollAt || 0)) < PLAN_SCROLL_QUIET_MS && (lastScrollAt || 0) > 0;
}

/**
 * Run `refresh` unless the guard says skip. Returns true when it ran.
 * env: { doc, now, lastScrollAt } (all optional, for tests).
 */
export async function planAutoRefresh(refresh, env = {}) {
  const doc = env.doc || globalThis.document;
  const now = env.now != null ? env.now : Date.now();
  const lastScrollAt = env.lastScrollAt != null ? env.lastScrollAt : _lastScrollAt;
  if (planRefreshShouldSkip({ activeElement: doc && doc.activeElement, lastScrollAt, now })) {
    return false;
  }
  await refresh();
  return true;
}

/** Install the scroll listener once (capture: the scroller is not always window). */
export function planRefreshInit(doc = globalThis.document) {
  if (!doc || doc.__planRefreshInit) return;
  doc.__planRefreshInit = true;
  doc.addEventListener("scroll", () => planNoteScroll(), { capture: true, passive: true });
  doc.addEventListener("wheel", () => planNoteScroll(), { passive: true });
  doc.addEventListener("touchmove", () => planNoteScroll(), { passive: true });
}

function _syncAttrs(from, to) {
  for (const a of Array.from(from.attributes)) {
    if (!to.hasAttribute(a.name)) from.removeAttribute(a.name);
  }
  for (const a of Array.from(to.attributes)) {
    if (from.getAttribute(a.name) !== a.value) from.setAttribute(a.name, a.value);
  }
}

/** Patch `oldParent`'s children to match `newParent`'s, touching only what differs. */
export function planPatchChildren(oldParent, newParent) {
  const olds = Array.from(oldParent.childNodes);
  const news = Array.from(newParent.childNodes);
  const n = Math.max(olds.length, news.length);
  for (let i = 0; i < n; i++) {
    const o = olds[i], w = news[i];
    if (!w) { oldParent.removeChild(o); continue; }
    if (!o) { oldParent.appendChild(w); continue; }
    if (o.isEqualNode(w)) continue;
    const sameShell = o.nodeType === 1 && w.nodeType === 1 && o.tagName === w.tagName &&
      o.id === w.id && (o.id || o.className === w.className);
    if (sameShell) {
      _syncAttrs(o, w);
      planPatchChildren(o, w);
    } else {
      oldParent.replaceChild(w, o);
    }
  }
}

/** Replace `el`'s content with `html`, patching in place. */
export function planPatchHtml(el, html) {
  const tpl = el.ownerDocument.createElement("div");
  tpl.innerHTML = html;
  planPatchChildren(el, tpl);
}
