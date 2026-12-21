/* Full-log viewer (issue #2998): full-height log for one ticket + step, with
 * the activity feed, Raw toggle, follow-tail and copy. Never opens the
 * failure drawer; that opens only for failed tickets (see failure-drawer.js).
 */

import { hasStreamJson, feedBodyHtml, feedToggleHtml, isRaw, feedInit } from "./activity-feed.js";
import { isAtBottom } from "./run-log-events.js";

const _esc = (s) =>
  String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const POLL_MS = 3000;

/** Viewer state; follow-tail starts on. */
export const lvState = { open: false, issue: null, step: "", runId: "", text: "", follow: true, key: 0 };
let _timer = null;
let _doc = null;
let _fetch = null;

const _seg = (v) => encodeURIComponent(String(v));
export function viewerLogUrl({ runId, issue, step }) {
  return `/api/sprints/dispatch/${_seg(runId)}/log?issue=${_seg(issue)}&step=${_seg(step)}&tail=100000`;
}

/** Follow-tail rule: user scrolling away from the bottom turns it off; returning turns it on. */
export function followAfterScroll(el) { return isAtBottom(el); }

export function viewerHtml(st, raw = isRaw()) {
  return `<div class="lv-overlay" data-ref="run.log-viewer" role="dialog" aria-label="Full log" ` +
    `style="position:fixed;inset:0;z-index:var(--z-sticky-top,100);display:flex;flex-direction:column;background:var(--surface,#fff)">` +
    `<div class="lv-bar" style="display:flex;align-items:center;gap:8px;padding:10px 16px;border-bottom:1px solid var(--border,#e4e4e7)">` +
    `<b>Full log</b><span class="mono" style="color:var(--text-sub);font-size:12px">#${_esc(st.issue)} · ${_esc(st.step)}</span>` +
    `<span style="margin-left:auto;display:flex;gap:6px;align-items:center">` +
    `<span class="lv-toggle">${feedToggleHtml(raw)}</span>` +
    `<button type="button" class="btn sm lv-follow" aria-pressed="${st.follow}">Follow tail${st.follow ? ": on" : ": off"}</button>` +
    `<button type="button" class="btn sm lv-copy">Copy</button>` +
    `<button type="button" class="btn sm lv-close" aria-label="Close">Close</button></span></div>` +
    `<pre class="lv-body mono" style="flex:1;margin:0;overflow:auto;padding:12px 16px;white-space:pre-wrap;font-size:12px;background:var(--surface-2,#18181b);color:var(--text)"></pre></div>`;
}

function _root() {
  let r = _doc.getElementById("lv-root");
  if (!r) { r = _doc.createElement("div"); r.id = "lv-root"; _doc.body.appendChild(r); }
  return r;
}

function _paintBody() {
  const body = _doc && _doc.querySelector("#lv-root .lv-body");
  if (!body) return;
  const t = lvState.text;
  if (isRaw() || !hasStreamJson(t)) body.textContent = t;
  else body.innerHTML = feedBodyHtml(t, false);
  if (lvState.follow) body.scrollTop = body.scrollHeight;
}

function _paintChrome() {
  const r = _doc.getElementById("lv-root");
  if (!r) return;
  const f = r.querySelector(".lv-follow");
  if (f) { f.setAttribute("aria-pressed", String(lvState.follow)); f.textContent = `Follow tail${lvState.follow ? ": on" : ": off"}`; }
  const tg = r.querySelector(".lv-toggle");
  if (tg) tg.innerHTML = feedToggleHtml(isRaw());
}

export async function lvFetch() {
  if (!lvState.open || !_fetch) return;
  const key = lvState.key;
  try {
    const r = await _fetch(viewerLogUrl(lvState));
    if (key !== lvState.key || !lvState.open) return;
    lvState.text = r.ok ? await r.text() : `Log unavailable (HTTP ${r.status})`;
  } catch (_) {
    if (key !== lvState.key) return;
    lvState.text = "Log unavailable";
  }
  _paintBody();
}

export function openLogViewer({ runId, issue, step }, doc = globalThis.document, f = globalThis.fetch) {
  _doc = doc; _fetch = f ? f.bind(globalThis) : null;
  Object.assign(lvState, { open: true, issue, step, runId, text: "", follow: true, key: lvState.key + 1 });
  _root().innerHTML = viewerHtml(lvState);
  if (_timer) clearInterval(_timer);
  _timer = setInterval(lvFetch, POLL_MS);
  return lvFetch();
}

export function closeLogViewer() {
  lvState.open = false; lvState.key += 1;
  if (_timer) { clearInterval(_timer); _timer = null; }
  const r = _doc && _doc.getElementById("lv-root");
  if (r) r.innerHTML = "";
}

export function copyLog(nav = globalThis.navigator) {
  return nav && nav.clipboard ? nav.clipboard.writeText(lvState.text) : Promise.resolve();
}

/** Click handler, exported for tests. Returns true when it handled the click. */
export function handleViewerClick(e, doc = globalThis.document, f = globalThis.fetch) {
  const t = e.target && e.target.closest ? e.target : null;
  if (!t) return false;
  const open = t.closest("[data-lv-open]");
  if (open) {
    if (e.preventDefault) e.preventDefault();
    openLogViewer({ runId: open.dataset.lvRun, issue: open.dataset.lvOpen, step: open.dataset.lvStep }, doc, f);
    return true;
  }
  if (!lvState.open) return false;
  if (t.closest(".lv-close")) { closeLogViewer(); return true; }
  if (t.closest(".lv-copy")) { copyLog(); return true; }
  if (t.closest(".lv-follow")) {
    lvState.follow = !lvState.follow; _paintChrome(); _paintBody(); return true;
  }
  return false;
}

export function logViewerInit(doc = globalThis.document, f = globalThis.fetch) {
  if (!doc || doc.__logViewerInit) return;
  doc.__logViewerInit = true;
  doc.addEventListener("click", (e) => { handleViewerClick(e, doc, f); });
  doc.addEventListener("scroll", (e) => {
    const el = e.target;
    if (lvState.open && el && el.classList && el.classList.contains("lv-body")) {
      const on = followAfterScroll(el);
      if (on !== lvState.follow) { lvState.follow = on; _doc = doc; _paintChrome(); }
    }
  }, true);
  doc.addEventListener("keydown", (e) => { if (e.key === "Escape" && lvState.open) closeLogViewer(); });
  feedInit(doc, () => { _doc = doc; _paintChrome(); _paintBody(); });
}
