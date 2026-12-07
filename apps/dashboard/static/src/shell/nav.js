/* Project header + Plan/Run/History/More tab navigation (issue #2493).
 *
 * Pure helpers (exported for node --test) plus thin DOM glue. Plan, Run and
 * History are views of the existing sprint-mgmt pane (board/running/history
 * sub-views); More groups Issues, Brain, Deploy and Settings. There is no
 * Failures tab: failures are History filtered to failed tickets.
 */
/* global _deepLinkView, _deepLinkFilter, _slug, _activeTab, _smgmtSubView, _projectData, _cachedFullRepo,
          switchTab, _smgmtShowSubView, histFilterChange */

export const MORE_TABS = ["tickets", "brain", "deploy", "bulk-create", "settings"];
const SUBVIEW_TO_TOP = { board: "plan", running: "run", history: "history" };
const TOP_TO_SUBVIEW = { plan: "board", run: "running", history: "history" };
export const TOP_TABS = ["plan", "run", "history", "more"];

/** Top-level tab ('plan'|'run'|'history'|'more'|null) for a route state. */
export function topTabFor(tab, subView) {
  if (tab === "global-settings") return null;
  if (tab === "sprint-mgmt") return SUBVIEW_TO_TOP[subView || "board"] || "plan";
  if (MORE_TABS.includes(tab)) return "more";
  return "plan";
}

/**
 * Normalise a legacy Failures route (`#failures` hash, /project/x/failures)
 * to the History view with the failed filter applied. Other states pass through.
 */
export function resolveLegacyRoute(state, hash) {
  const h = String(hash || "").replace(/^#\/?/, "").toLowerCase();
  if ((state && state.tab === "failures") || h === "failures") {
    return { ...state, tab: "sprint-mgmt", view: "history", filter: "failed" };
  }
  return state;
}

/** Distinct failed-ticket count from GET /api/failures rows. */
export function failedTicketCount(rows) {
  if (!Array.isArray(rows)) return 0;
  const ids = new Set();
  let unnumbered = 0;
  rows.forEach((r) => {
    if (r && r.issue_number) ids.add(String(r.issue_number));
    else unnumbered += 1;
  });
  return ids.size + unnumbered;
}

/** Badge presentation: hidden at zero. */
export function failedBadgeState(count) {
  const n = Number(count) > 0 ? Number(count) : 0;
  return { text: n > 0 ? String(n) : "", hidden: n === 0 };
}

/** Live dot state from an EventSource readyState-ish boolean. */
export function liveState(connected) {
  return connected ? "live" : "offline";
}

// ── DOM glue ──────────────────────────────────────────────────────────────────

export function syncTopTabs() {
  const top = topTabFor(_activeTab, typeof _smgmtSubView === "string" ? _smgmtSubView : "board");
  TOP_TABS.forEach((t) => {
    const btn = document.getElementById(t === "more" ? "stab-more-trigger" : "stab-" + t);
    if (!btn) return;
    const on = t === top;
    btn.classList.toggle("active", on);
    btn.setAttribute("aria-selected", String(on));
    btn.tabIndex = on || (top === null && t === "plan") ? 0 : -1;
  });
  document.querySelectorAll("#stab-group-more .stab-dropdown .stab").forEach((b) => {
    const on = b.id === "stab-" + _activeTab;
    b.classList.toggle("active", on);
    b.setAttribute("aria-selected", String(on));
  });
}

/** Set the page-level one-shot deep-link state (globals live in project.html). */
export function setDeepLink(view, filter) {
  try {
    _deepLinkView = view;
    _deepLinkFilter = filter;
  } catch (_) {
    /* globals absent (non-project page / tests) */
  }
}

export function projNavTop(name) {
  const sub = TOP_TO_SUBVIEW[name];
  if (!sub) return;
  setDeepLink(null, null);
  const qs = "?view=" + sub;
  window.history.pushState(
    { slug: _slug, tab: "sprint-mgmt" },
    "",
    "/project/" + encodeURIComponent(_slug) + "/sprint-mgmt" + qs,
  );
  switchTab("sprint-mgmt", false);
  _smgmtShowSubView(sub);
  syncTopTabs();
}

export function setLiveState(connected) {
  const el = document.getElementById("proj-live");
  if (!el) return;
  const st = liveState(connected);
  el.setAttribute("data-state", st);
  el.classList.toggle("is-live", st === "live");
  const t = el.querySelector(".proj-live-text");
  if (t) t.textContent = st === "live" ? "Live" : "Offline";
}

let _failedFilterOn = false;
export function isFailedFilterOn() {
  return _failedFilterOn;
}

/** History filter: "failed" shows the failed-ticket list, "" shows all tickets. */
export function histFilterChange(value) {
  _failedFilterOn = value === "failed";
  const sel = document.getElementById("hist-filter-select");
  if (sel) sel.value = _failedFilterOn ? "failed" : "";
  const wrap = document.getElementById("hist-failed-wrap");
  if (wrap) wrap.hidden = !_failedFilterOn;
  const ledger = document.getElementById("hist-ledger");
  if (ledger) ledger.hidden = _failedFilterOn;
  if (_failedFilterOn && typeof globalThis.failuresInit === "function") globalThis.failuresInit();
}

export function applyFailedBadge(count) {
  const b = document.getElementById("nav-failed-badge");
  if (!b) return;
  const s = failedBadgeState(count);
  b.textContent = s.text;
  b.hidden = s.hidden;
}

export async function refreshFailedBadge() {
  const repo =
    (typeof _projectData !== "undefined" && _projectData && _projectData.repo) ||
    (_cachedFullRepo && _cachedFullRepo[_slug]);
  if (!repo) return;
  try {
    const resp = await fetch("/api/failures?project=" + encodeURIComponent(repo));
    if (!resp.ok) return;
    applyFailedBadge(failedTicketCount(await resp.json()));
  } catch (_) {
    /* leave badge as-is */
  }
}

// Menu keyboard/outside handling: Escape closes the ⋯ and More menus.
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (typeof globalThis.closeCreateMenu === "function") globalThis.closeCreateMenu();
  document.querySelectorAll(".stab-group.open").forEach((g) => {
    g.classList.remove("open");
    const t = g.querySelector(".stab-trigger");
    if (t) {
      t.setAttribute("aria-expanded", "false");
      t.focus();
    }
  });
});
