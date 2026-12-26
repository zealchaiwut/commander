/* Shared /api/status poller (issue #2922).
 *
 * ONE recurring poll of GET /api/status every 10s (project-scoped data is part
 * of that payload). Sidebar, Overview, Plan, Run and the History badges
 * subscribe to it instead of running their own recurring fetches.
 *
 *  - pauses while document.visibilityState === 'hidden'; on becoming visible
 *    again it refreshes immediately, then resumes the 10s cadence.
 *  - limitedFetch() caps in-flight API requests at MAX_IN_FLIGHT (3) per tab;
 *    excess requests queue FIFO.
 *  - dispatchRunCached() serves /api/sprints/dispatch/{run_id} from a cache
 *    that is refreshed only when the shared poll reports the run changed, so
 *    the Run/Plan views no longer issue recurring dispatch requests.
 */

export const STATUS_POLL_MS = 10000;
export const MAX_IN_FLIGHT = 3;

/** FIFO concurrency limiter around a fetch implementation. */
export function createLimitedFetch(fetchImpl, max = MAX_IN_FLIGHT) {
  let inFlight = 0;
  const queue = [];
  const stats = { peak: 0, started: 0 };
  function pump() {
    while (inFlight < max && queue.length) {
      const job = queue.shift();
      inFlight++;
      stats.started++;
      if (inFlight > stats.peak) stats.peak = inFlight;
      Promise.resolve()
        .then(() => fetchImpl(job.url, job.opts))
        .then(job.resolve, job.reject)
        .finally(() => { inFlight--; pump(); });
    }
  }
  function limitedFetch(url, opts) {
    return new Promise((resolve, reject) => {
      queue.push({ url, opts, resolve, reject });
      pump();
    });
  }
  limitedFetch.stats = stats;
  limitedFetch.inFlight = () => inFlight;
  return limitedFetch;
}

/** Signature of the parts of a run the Run/Plan views care about. */
export function runVersion(status, runId) {
  for (const p of (status && status.projects) || []) {
    const r = p && p.running;
    if (r && r.run_id === runId) {
      return [r.status, r.done, r.failed, r.running, r.queued, r.current_issue, r.current_step].join("|");
    }
  }
  return "ended"; // not active any more: one final fetch picks up the terminal state
}

export function createStatusPoller({
  fetchFn = globalThis.fetch && globalThis.fetch.bind(globalThis),
  doc = globalThis.document,
  intervalMs = STATUS_POLL_MS,
  setIntervalFn = globalThis.setInterval,
  clearIntervalFn = globalThis.clearInterval,
  getProject = () => null,
} = {}) {
  const limitedFetch = createLimitedFetch(fetchFn);
  const subs = new Set();
  const runCache = new Map(); // runId -> { version, data, pending }
  let latest = null;
  let timer = null;
  let started = false;
  let refreshing = null;
  let lastError = false;

  const hidden = () => !!doc && doc.visibilityState === "hidden";

  const errSubs = new Set();
  function notifyErr() {
    for (const fn of [...errSubs]) { try { fn(); } catch (_) { /* isolate */ } }
  }
  function onError(fn) { errSubs.add(fn); return () => errSubs.delete(fn); }

  async function refresh() {
    if (refreshing) return refreshing;
    refreshing = (async () => {
      try {
        const proj = getProject();
        const url = "/api/status" + (proj ? `?project=${encodeURIComponent(proj)}` : "");
        const r = await limitedFetch(url);
        if (!r || !r.ok) { lastError = true; notifyErr(); return latest; }
        latest = await r.json();
        lastError = false;
        for (const fn of [...subs]) { try { fn(latest); } catch (_) { /* isolate subscribers */ } }
      } catch (_) { lastError = true; notifyErr(); /* keep last good */ }
      return latest;
    })().finally(() => { refreshing = null; });
    return refreshing;
  }

  function stopTimer() {
    if (timer !== null) { clearIntervalFn(timer); timer = null; }
  }
  function startTimer() {
    stopTimer();
    timer = setIntervalFn(() => { if (!hidden()) refresh(); }, intervalMs);
  }
  function onVisibility() {
    if (hidden()) { stopTimer(); return; }
    refresh();      // immediate refresh on becoming visible
    startTimer();
  }

  function start() {
    if (started) return;
    started = true;
    if (doc && doc.addEventListener) doc.addEventListener("visibilitychange", onVisibility);
    if (!hidden()) { refresh(); startTimer(); }
  }
  function stop() {
    started = false;
    stopTimer();
    if (doc && doc.removeEventListener) doc.removeEventListener("visibilitychange", onVisibility);
  }

  function subscribe(fn) {
    subs.add(fn);
    if (latest) { try { fn(latest); } catch (_) { /* ignore */ } }
    return () => subs.delete(fn);
  }

  /** Dispatch run snapshot, refetched only when the shared poll says it changed. */
  async function dispatchRunCached(runId, { force = false } = {}) {
    if (!runId) return null;
    const version = runVersion(latest, runId);
    const hit = runCache.get(runId);
    if (hit && !force && (hit.pending || hit.version === version)) {
      return hit.pending ? hit.pending : hit.data;
    }
    const entry = hit || { version: null, data: null, pending: null };
    runCache.set(runId, entry);
    entry.pending = (async () => {
      try {
        const r = await limitedFetch(`/api/sprints/dispatch/${encodeURIComponent(runId)}`);
        if (r && r.ok) { entry.data = await r.json(); entry.version = version; }
      } catch (_) { /* keep last good */ }
      return entry.data;
    })().finally(() => { entry.pending = null; });
    return entry.pending;
  }

  return {
    start, stop, refresh, subscribe, onError, getError: () => lastError, limitedFetch, dispatchRunCached,
    getLatest: () => latest,
    _isRunning: () => timer !== null,
  };
}

// ── Page singleton ────────────────────────────────────────────────────────────
let _shared = null;
export function getSharedStatusPoller() {
  if (!_shared) {
    _shared = createStatusPoller({
      // Phone: every project (the switcher on Plan/Run/Create lists them all).
      getProject: () => {
        try {
          if (globalThis.matchMedia && globalThis.matchMedia("(max-width:767px)").matches) return null;
        } catch (_) { /* no matchMedia */ }
        return typeof globalThis._snavRepo === "function" ? globalThis._snavRepo() : null;
      },
    });
  }
  return _shared;
}
