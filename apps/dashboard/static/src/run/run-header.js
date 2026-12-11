/* Run view live header (issue #2500). Selector: run.header.
 *
 * Pure derivation/render helpers plus a small DOM driver. Data comes from
 * GET /api/sprints/dispatch/{run_id}; Stop uses the existing stop endpoint,
 * Pause / Skip use the #2500 endpoints. Desktop, light theme, vanilla JS.
 */

const _esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const ACTIVE = new Set(["queued", "running"]);
const STATUS_TEXT = {
  queued: "Queued", running: "Running", paused: "Paused", stopped: "Stopped",
  done: "Completed", failed: "Failed", interrupted: "Interrupted",
};
const SEG_COLOR = {
  done: "#16A34A", failed: "#DC2626", running: "#2563EB", skipped: "#A1A1AA", queued: "#E4E4E7",
};

/** Status text; "Stopping" while a stop is in flight is the caller's `stopping`. */
export function runStatusLabel(run, stopping = false) {
  if (!run) return "No active run";
  if (stopping && ACTIVE.has(run.status)) return "Stopping";
  if (run.status === "running" && run.pause_pending) return "Running · pausing";
  return STATUS_TEXT[run.status] || String(run.status || "Unknown");
}

/** Fallback-safe "Started by" text; never "undefined"/"null". */
export function startedByLabel(run) {
  const v = run && run.started_by;
  if (v === undefined || v === null || String(v).trim() === "") return "Started by unknown";
  return `Started by ${String(v).trim()}`;
}

/** Overnight retries as a number; 0 stays 0. */
export function retriesCount(run) {
  const n = Number(run && run.overnight_retries);
  return Number.isFinite(n) && n >= 0 ? n : 0;
}

/** One segment per ticket, state from the API's per-ticket statuses. */
export function deriveSegments(run) {
  const list = (run && run.ticket_statuses) || [];
  return list.map((t) => ({ issue: t.issue, state: t.status }));
}

/** Counters derived from segments so they can never disagree with the bar. */
export function deriveCounters(run) {
  const segs = deriveSegments(run);
  const c = { done: 0, failed: 0, skipped: 0, running: 0, queued: 0, total: segs.length };
  for (const s of segs) if (s.state in c) c[s.state] += 1;
  return c;
}

/** Enabled/pressed state of the three controls. */
export function controlStates(run, busy = {}) {
  const active = !!run && ACTIVE.has(run.status);
  const pausePending = !!run && (run.status === "paused" || !!run.pause_pending);
  const hasCurrent = !!run && run.status === "running" && run.current_issue != null;
  return {
    pause: { disabled: !active || pausePending || !!busy.pause, pressed: pausePending },
    skip: { disabled: !hasCurrent || !!busy.skip },
    stop: { disabled: !active || !!busy.stop },
  };
}

/** "Overnight queue 2/5" text, or "" when no queue is active (#2706). */
export function overnightQueueLabel(q) {
  if (!q || typeof q !== "object") return "";
  const c = Number(q.completed), t = Number(q.total);
  if (!Number.isFinite(c) || !Number.isFinite(t) || t <= 0) return "";
  return `Overnight queue ${c}/${t}`;
}

export function runHeaderHtml(run, opts = {}) {
  const { busy = {}, error = "", stopping = false, queue = null } = opts;
  const queueText = overnightQueueLabel(queue);
  const c = deriveCounters(run);
  const st = controlStates(run, busy);
  const segs = deriveSegments(run).map((s) =>
    `<span class="run-hdr-seg" data-state="${_esc(s.state)}" data-issue="${_esc(s.issue)}" ` +
    `style="flex:1;background:${SEG_COLOR[s.state] || SEG_COLOR.queued}"></span>`).join("");
  const label = run ? _esc(run.sprint_label || "") : "";
  const btn = (ref, text, s, extra = "") =>
    `<button class="btn run-hdr-btn" type="button" data-ref="${ref}" data-action="${ref.split(".").pop()}"` +
    `${s.disabled ? " disabled" : ""}${s.pressed ? ' aria-pressed="true"' : ""}${extra}>${text}</button>`;
  return `<section class="card run-hdr" data-ref="run.header">` +
    `<div class="run-hdr-top">` +
    `<span class="chip run-hdr-status" data-ref="run.header.status" data-status="${_esc(run ? run.status : "none")}">${_esc(runStatusLabel(run, stopping))}</span>` +
    `<h2 class="run-hdr-sprint" data-ref="run.header.sprint">${label}</h2>` +
    (queueText ? `<span class="chip" data-ref="run.header.overnight-queue">${_esc(queueText)}</span>` : "") +
    (run ? `<span class="chip" data-ref="run.header.started-by">${_esc(startedByLabel(run))}</span>` +
      `<span class="chip" data-ref="run.header.retries">Overnight · retries used <b>${retriesCount(run)}</b></span>` : "") +
    `<div class="run-hdr-controls">` +
    btn("run.header.pause", st.pause.pressed ? "Pausing after current ticket" : "Pause after current ticket", st.pause) +
    btn("run.header.skip", "Skip current ticket", st.skip) +
    btn("run.header.stop", "Stop", st.stop) +
    `</div></div>` +
    `<div class="run-hdr-barrow"><div class="run-hdr-bar" data-ref="run.header.progress">${segs}</div>` +
    `<span class="mono" data-ref="run.header.progress-count">${c.done}/${c.total}</span></div>` +
    `<div class="run-hdr-counters" data-ref="run.header.counters">` +
    `<span><b data-k="done">${c.done}</b> done</span><span><b data-k="failed">${c.failed}</b> failed</span>` +
    `<span><b data-k="skipped">${c.skipped}</b> skipped</span><span><b data-k="total">${c.total}</b> total</span></div>` +
    `<div class="run-hdr-error" data-ref="run.header.error" role="alert"${error ? "" : " hidden"}>${_esc(error)}</div>` +
    `</section>`;
}

// ── DOM driver ───────────────────────────────────────────────────────────────
const _s = { queue: null, run: null, busy: {}, error: "", stopping: false, runId: null };

function _mount() {
  return typeof document !== "undefined" ? document.getElementById("run-header-mount") : null;
}

function _paint() {
  const m = _mount();
  if (m) m.innerHTML = runHeaderHtml(_s.run, _s);
}

async function _fetchRun(runId, f = globalThis.fetch) {
  const r = await f(`/api/sprints/dispatch/${encodeURIComponent(runId)}`);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

/** Called on every Run-view refresh with the live snapshot (carries dispatch.run_id). */
export async function runHeaderUpdate(live, f = globalThis.fetch) {
  try {
    const r = await f("/api/status");
    _s.queue = r && r.ok ? ((await r.json()).overnight_queue || null) : null;
  } catch (_) { _s.queue = null; }
  const runId = live && live.dispatch && live.dispatch.run_id;
  if (!runId) {
    _s.run = null; _s.runId = null; _s.stopping = false;
    _paint();
    return;
  }
  _s.runId = runId;
  try {
    _s.run = await _fetchRun(runId, f);
    if (!ACTIVE.has(_s.run.status)) _s.stopping = false;
  } catch (_) { /* keep last good state */ }
  _paint();
}

export async function runHeaderAction(action, f = globalThis.fetch) {
  if (!_s.runId || _s.busy[action]) return;
  const url = `/api/sprints/dispatch/${encodeURIComponent(_s.runId)}/${action === "stop" ? "stop" : action}`;
  _s.busy[action] = true; _s.error = ""; _paint();
  try {
    const r = await f(url, { method: "POST" });
    if (!r.ok) {
      let msg = `HTTP ${r.status}`;
      try { const j = await r.json(); if (j && j.detail) msg = String(j.detail); } catch (_) { /* keep */ }
      throw new Error(msg);
    }
    if (action === "stop") _s.stopping = true;
    _s.run = await _fetchRun(_s.runId, f).catch(() => _s.run);
  } catch (e) {
    _s.error = `Could not ${action}: ${e.message}`;
  } finally {
    _s.busy[action] = false;
    _paint();
  }
}

export function runHeaderInit(doc = globalThis.document) {
  if (!doc || doc.__runHeaderInit) return;
  doc.__runHeaderInit = true;
  doc.addEventListener("click", (e) => {
    const b = e.target.closest && e.target.closest('[data-ref="run.header"] .run-hdr-btn');
    if (b && !b.disabled) runHeaderAction(b.dataset.action);
  });
  _paint();
}
