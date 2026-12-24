/**
 * Shell resilience (issue #2854): the sidebar, project header and tabs are
 * rendered from a localStorage cache before any network call, updated in
 * place on refresh, and never cleared when a refresh fails. Offline is only
 * shown after OFFLINE_THRESHOLD consecutive failed health checks.
 */

export const CACHE_KEYS = {
  sidebar: "commander.shell.sidebar",
  header: "commander.shell.header",
  tabs: "commander.shell.tabs",
};
import { headerFreshness } from "./refresh-state.js";
export const OFFLINE_THRESHOLD = 2;

function _store(storage) {
  if (storage) return storage;
  try {
    return globalThis.localStorage || null;
  } catch (_) {
    return null;
  }
}

/** Read a cached response ({data, ts}) or null. */
export function cacheRead(key, storage) {
  const s = _store(storage);
  if (!s) return null;
  try {
    const raw = s.getItem(key);
    if (!raw) return null;
    const v = JSON.parse(raw);
    return v && typeof v === "object" && "data" in v ? v : null;
  } catch (_) {
    return null;
  }
}

/** Persist a successful response with its timestamp. */
export function cacheWrite(key, data, ts, storage) {
  const s = _store(storage);
  if (!s) return;
  try {
    s.setItem(key, JSON.stringify({ data, ts: ts == null ? Date.now() : ts }));
  } catch (_) {
    /* quota or private mode: cache is best-effort */
  }
}

/**
 * Render synchronously from cache, before any network response.
 * @returns {boolean} true when something was rendered
 */
export function renderFromCache(render, storage, slug) {
  const sidebar = cacheRead(CACHE_KEYS.sidebar, storage);
  let header = cacheRead(CACHE_KEYS.header, storage);
  // #3073: the header cache is one slot; ignore it unless it belongs to the
  // project in the URL, so another project's data never paints first.
  if (slug && header && !(header.data && header.data.slug === slug)) header = null;
  const tabs = cacheRead(CACHE_KEYS.tabs, storage);
  if (sidebar && render.sidebar) render.sidebar(sidebar.data);
  if (header && header.data && render.header) render.header(header.data);
  if (tabs && render.tabs) render.tabs(tabs.data);
  return !!(sidebar || header || tabs);
}

/** Stale-since hint text for a cache timestamp, or "" when fresh. */
export function staleHintText(ts, now) {
  if (!ts) return "";
  const mins = Math.max(0, Math.round(((now == null ? Date.now() : now) - ts) / 60000));
  return mins < 1 ? "Showing last known data" : "Showing data from " + mins + " min ago";
}

let _lastStaleText = "";
export function setStaleHint(text) {
  if (typeof document === "undefined") return;
  _lastStaleText = text || "";
  const el = document.getElementById("shell-stale-hint");
  if (!el) return;
  // #2908: never show the stale label while the Live chip is showing.
  const live = document.getElementById("proj-live");
  const state = live ? live.getAttribute("data-state") : "pending";
  const shown = headerFreshness(state, _lastStaleText).staleText;
  el.textContent = shown;
  el.hidden = !shown;
}

/**
 * Refresh sidebar + header from /api/home. On success: cache and render in
 * place. On failure: touch nothing in the DOM; show the stale hint only.
 * @returns {Promise<boolean>} true on success
 */
export async function refreshShell({ fetchHome, slug, render, storage, now, onHealth }) {
  try {
    const data = await fetchHome();
    const projects = data.projects || [];
    const proj = projects.find((p) => p.slug === slug) || null;
    cacheWrite(CACHE_KEYS.sidebar, projects, now, storage);
    if (proj) cacheWrite(CACHE_KEYS.header, proj, now, storage);
    cacheWrite(CACHE_KEYS.tabs, { ok: true }, now, storage);
    render.sidebar(projects);
    if (proj) render.header(proj);
    setStaleHint("");
    if (onHealth) onHealth(true);
    return true;
  } catch (_) {
    const cached = cacheRead(CACHE_KEYS.sidebar, storage);
    setStaleHint(cached ? staleHintText(cached.ts, now) : "");
    if (onHealth) onHealth(false);
    return false;
  }
}

/** Counts consecutive failed health checks; Offline only at the threshold. */
export function createHealthTracker(onChange, threshold = OFFLINE_THRESHOLD) {
  let failures = 0;
  let state = null;
  const set = (s) => {
    if (s === state) return;
    state = s;
    onChange(s);
  };
  return {
    report(ok) {
      if (ok) {
        failures = 0;
        set(true);
      } else {
        failures += 1;
        if (failures >= threshold) set(false);
        // A single failure keeps the last state and does nothing visible.
      }
      return state;
    },
    get failures() {
      return failures;
    },
    get state() {
      return state;
    },
  };
}
