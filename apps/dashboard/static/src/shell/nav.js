/* Project header + Plan/Run/History/More tab navigation (issue #2493).
 *
 * Pure helpers (exported for node --test) plus thin DOM glue. Plan, Run and
 * History are views of the existing sprint-mgmt pane (board/running/history
 * sub-views); More groups Issues, Deploy and Settings. There is no
 * Failures tab: failures are History filtered to failed tickets.
 */
/* global _deepLinkView, _deepLinkFilter, _slug, _activeTab, _smgmtSubView, _projectData, _cachedFullRepo,
          switchTab, _smgmtShowSubView, histFilterChange */

export const MORE_TABS = ["tickets", "deploy", "settings"];
const SUBVIEW_TO_TOP = { board: "plan", running: "run", history: "history" };
const TOP_TO_SUBVIEW = { plan: "board", run: "running", history: "history" };
export const TOP_TABS = ["plan", "run", "history", "more"];

/** Top-level tab ('plan'|'run'|'history'|'more'|null) for a route state. */
export function topTabFor(tab, subView) {
  if (tab === "global-settings") return null;
  if (tab === "sprint-mgmt") return SUBVIEW_TO_TOP[subView || "board"] || "plan";
  if (tab === "bulk-create") return null; // Create is its own screen; More is not highlighted (#3007)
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

/** Sprints needing action now, from GET /api/sprints/history/counts. */
export function sprintsNeedingActionCount(counts) {
  const c = counts || {};
  return ["failed", "partial", "ready", "signoff"].reduce((n, k) => n + (Number(c[k]) > 0 ? Number(c[k]) : 0), 0);
}

/** Badge presentation: hidden at zero. */
export function failedBadgeState(count) {
  const n = Number(count) > 0 ? Number(count) : 0;
  return { text: n > 0 ? String(n) : "", hidden: n === 0 };
}

/** Live dot state from an EventSource readyState-ish boolean. */
export function liveState(connected) {
  if (connected === null || connected === undefined) return "pending";
  return connected ? "live" : "offline";
}

/** Env chip + banner view-model; null until the instance config has loaded (#2845). */
export function envChipState(info) {
  if (!info) return null;
  const env = String(info.env || info.environment || "").toLowerCase();
  const parts = [];
  if (env) parts.push(env.toUpperCase());
  if (info.port) parts.push(":" + info.port);
  const sha = String(info.sha || "").slice(0, 8);
  const branch = info.branch && info.branch !== "unknown" ? info.branch : "";
  if (sha && sha !== "unknown") parts.push((branch ? branch + " " : "") + sha);
  return { text: parts.join(" · "), env, banner: env !== "" && env !== "prd" };
}

export function applyEnvChip(info) {
  const st = envChipState(info);
  const chip = document.getElementById("env-chip");
  const banner = document.getElementById("env-banner");
  if (!st || !st.text) return;
  if (chip) {
    chip.textContent = st.text;
    chip.setAttribute("data-env", st.env);
    chip.hidden = false;
  }
  if (banner) {
    banner.setAttribute("data-env", st.env);
    banner.hidden = !st.banner;
  }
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
  if (t) t.textContent = st === "live" ? "Live" : st === "offline" ? "Paused" : "";
  // No Paused chip before the first connection result: skeleton until then.
  el.hidden = st === "pending";
  const skel = document.getElementById("proj-live-skel");
  if (skel) skel.hidden = st !== "pending";
  // #2908: Live and the stale-data label are never shown together.
  const hint = document.getElementById("shell-stale-hint");
  // Stale text only while Paused (offline).
  if (hint && st !== "offline") hint.hidden = true;
  else if (hint && hint.textContent) hint.hidden = false;
}

if (typeof document !== "undefined" && document.addEventListener) {
  document.addEventListener("commander:env", (e) => applyEnvChip(e.detail));
  if (globalThis.commanderEnvInfo) applyEnvChip(globalThis.commanderEnvInfo);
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
    // Sprints that need action now (not every ticket that ever failed).
    const resp = await fetch("/api/sprints/history/counts?project=" + encodeURIComponent(repo));
    if (!resp.ok) return;
    applyFailedBadge(sprintsNeedingActionCount(await resp.json()));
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
