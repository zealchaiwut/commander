/* Run-tab visibility gate (issue #2995).
 *
 * Run/timeline/events/log fetches start only while the Run tab is visible and
 * stop when it is hidden. project.html calls setRunVisible() on every tab /
 * sub-view switch; the document's own visibility is folded in by isRunVisible().
 * Until the page first reports (undefined) the gate is permissive so that
 * isolated callers behave as before.
 */
let _tabVisible;
const _listeners = new Set();

export function isRunVisible(doc = globalThis.document) {
  if (doc && doc.visibilityState === "hidden") return false;
  return _tabVisible !== false;
}

export function setRunVisible(v) {
  const next = !!v;
  if (_tabVisible === next) return;
  _tabVisible = next;
  for (const fn of [..._listeners]) { try { fn(next); } catch (_) { /* isolate */ } }
}

export function onRunVisibleChange(fn) {
  _listeners.add(fn);
  return () => _listeners.delete(fn);
}

/** Test hook: back to the pre-report permissive state. */
export function _resetRunVisible() { _tabVisible = undefined; _listeners.clear(); }
