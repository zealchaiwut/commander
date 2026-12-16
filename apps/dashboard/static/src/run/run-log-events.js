/* Run view log tail + events timeline + idle state (issue #2502).
 * Selectors: run.log-tail, run.events, run.idle.
 *
 * Log tail: GET /api/sprints/dispatch/{run_id}/log (#2909), polled while a run is
 * active. Events: GET /api/sprints/dispatch/{run_id}/events. Idle state:
 * GET /api/run/idle. Desktop (>=1280px), light theme apart from the dark log.
 */

const _esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const ACTIVE = new Set(["queued", "running"]);
const POLL_MS = 3000;
const BOTTOM_SLACK_PX = 8;

// ── Pure helpers ─────────────────────────────────────────────────────────────

/** True when the scroller is at (or within slack of) the bottom. */
export function isAtBottom(el, slack = BOTTOM_SLACK_PX) {
  return el.scrollHeight - el.scrollTop - el.clientHeight <= slack;
}

/**
 * Auto-follow decision. `wasFollowing` is whether the user was at the bottom
 * before new content was written. Returns the scrollTop to apply, or null to
 * leave the scroll position untouched.
 */
export function nextScrollTop(wasFollowing, scrollHeight) {
  return wasFollowing ? scrollHeight : null;
}

/** Identifies the step whose log is tailed; null when there is nothing to tail. */
export function logTarget(run) {
  if (!run || !ACTIVE.has(run.status)) return null;
  if (run.current_issue == null || !run.current_step || !run.sprint_label) return null;
  return { runId: run.run_id, sprint: run.sprint_label, issue: run.current_issue, agent: run.current_step };
}

const _seg = (v) => encodeURIComponent(String(v));
const _logUrl = (t, tail) =>
  `/api/sprints/dispatch/${_seg(t.runId)}/log?issue=${_seg(t.issue)}&step=${_seg(t.agent)}&tail=${tail}`;
/** Dispatch step log, last 200 lines (#2909 endpoint, plain text). */
export function tailUrl(t) { return _logUrl(t, 200); }
export function fullLogUrl(t) { return _logUrl(t, 100000); }

const EVENT_LABEL = { dispatched: "Dispatched by", babysitter_reset: "Babysitter reset", heartbeat_expired: "Heartbeat expired", timeout: "Timed out", failure: "Failure" };
const EVENT_STYLE = {
  dispatched: "background:var(--blue-bg);color:var(--blue)",
  babysitter_reset: "background:var(--amber-bg);color:var(--amber)",
  heartbeat_expired: "background:var(--amber-bg);color:var(--amber)",
  timeout: "background:var(--red-bg);color:var(--red)",
  failure: "background:var(--red-bg);color:var(--red)",
};

export function fmtEventTime(iso) {
  const t = Date.parse(iso);
  if (!Number.isFinite(t)) return "";
  const d = new Date(t);
  const p = (n) => String(n).padStart(2, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

export function eventRowHtml(e) {
  const type = EVENT_LABEL[e.type] ? e.type : "failure";
  const detail = type === "dispatched" ? (e.dispatcher || "unknown") : (e.message || "");
  return `<div class="row run-ev-row" data-event-type="${_esc(type)}" style="display:flex;align-items:center;gap:10px;padding:6px 16px">` +
    `<span class="mono run-ev-time" style="color:var(--text-sub)">${_esc(fmtEventTime(e.at))}</span>` +
    `<span class="st run-ev-type" style="${EVENT_STYLE[type]}">${_esc(EVENT_LABEL[type])}</span>` +
    `<span class="run-ev-detail" style="min-width:0;overflow-wrap:anywhere">${_esc(detail)}</span></div>`;
}

export function eventsHtml(events) {
  const list = events && events.length
    ? events.map(eventRowHtml).join("")
    : `<div class="row run-ev-empty" style="padding:12px 16px;color:var(--text-sub)">No events yet</div>`;
  return `<section class="card" data-ref="run.events" style="margin-bottom:12px;background:var(--surface);border:1px solid var(--border);border-radius:10px">` +
    `<div style="padding:12px 16px"><b>Events</b></div>${list}</section>`;
}

/** Shell for the log panel. Log text is set via textContent, never innerHTML. */
export function logTailShellHtml(target) {
  return `<section class="card" data-ref="run.log-tail" style="margin-bottom:12px;background:var(--surface);border:1px solid var(--border);border-radius:10px">` +
    `<div style="display:flex;align-items:center;gap:8px;padding:12px 16px"><b>Now</b>` +
    `<span class="mono" style="color:var(--text-sub);font-size:12px">#${_esc(target.issue)} · ${_esc(target.agent)}</span>` +
    `<a class="btn sm run-log-full" style="margin-left:auto" href="${_esc(fullLogUrl(target))}" data-fd-log="${_esc(target.issue)}" data-fd-sprint="${_esc(target.sprint)}" data-fd-project="${_esc(target.project || "")}" data-fd-title="" data-fd-reason="">Full log</a></div>` +
    `<pre class="run-log-body mono" style="margin:0;height:260px;overflow:auto;padding:12px 16px;background:var(--surface-2);color:var(--text);` +
    `font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;white-space:pre-wrap;border-radius:0 0 10px 10px"></pre></section>`;
}

/** Write text into the log body honouring auto-follow. Returns the message state. */
export function applyLogText(body, text) {
  const was = isAtBottom(body);
  body.textContent = text;
  const top = nextScrollTop(was, body.scrollHeight);
  if (top !== null) body.scrollTop = top;
}

const _MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];

/** "30 Nov 12:25, 13 days ago" (UTC); "" when unparseable. */
export function fmtLastRun(iso, now = Date.now()) {
  const t = Date.parse(iso || "");
  if (!Number.isFinite(t)) return "";
  const d = new Date(t), p2 = (n) => String(n).padStart(2, "0");
  const days = Math.floor(Math.max(0, now - t) / 86400000);
  const ago = days === 0 ? "today" : days === 1 ? "1 day ago" : `${days} days ago`;
  return `${d.getUTCDate()} ${_MON[d.getUTCMonth()]} ${p2(d.getUTCHours())}:${p2(d.getUTCMinutes())}, ${ago}`;
}

export function idleHtml(idle, now = Date.now()) {
  const last = idle && idle.last_run;
  const next = idle && idle.next_sprint;
  let lastHtml = "";
  if (last) {
    const when = fmtLastRun(last.finished_at, now);
    lastHtml = `<div data-ref="run.idle.last">Last run <span class="chip" data-status="${_esc(last.status)}">${_esc(last.status)}</span> ` +
      `<span class="mono">${_esc(last.sprint_label || "")}</span> ` +
      `<span style="color:var(--text-sub)">${when ? `finished ${_esc(when)}` : "not finished"}</span> ` +
      `<a href="#" class="run-idle-history" data-ref="run.idle.history-link" data-label="${_esc(last.sprint_label || "")}">View in History</a></div>`;
  }
  const nextHtml = next
    ? `<div data-ref="run.idle.next"><b>Next ready sprint</b> <span class="mono">${_esc(next.label)}</span> ` +
      `<span style="color:var(--text-sub)">${_esc(next.ticket_count)} tickets</span> ` +
      `<button class="btn sm pri run-idle-run" type="button" data-label="${_esc(next.label)}">Run</button></div>`
    : "";
  return `<section class="card" data-ref="run.idle" style="padding:16px;display:grid;gap:10px;background:var(--surface);border:1px solid var(--border);border-radius:10px">` +
    `<p class="smgmt-running-empty-title" data-ref="run.idle.empty" style="margin:0">No sprint is running</p>${lastHtml}${nextHtml}</section>`;
}

// ── DOM driver ───────────────────────────────────────────────────────────────
const _s = { run: null, runId: null, target: null, key: "", timer: null, events: null, evSig: "" };
const _el = (id) => (typeof document !== "undefined" ? document.getElementById(id) : null);

function _stopPolling() {
  if (_s.timer) { clearInterval(_s.timer); _s.timer = null; }
}

export async function pollTail(f = globalThis.fetch) {
  const t = _s.target;
  const mount = _el("run-log-mount");
  const body = mount && mount.querySelector(".run-log-body");
  if (!t || !body) return;
  const key = _s.key;
  let msg = "";
  try {
    const r = await f(tailUrl(t));
    if (key !== _s.key) return; // target changed or polling stopped meanwhile
    if (!r.ok) msg = `Log unavailable (HTTP ${r.status})`;
    else {
      const text = await r.text();
      if (!text) msg = "No log output yet";
      else { applyLogText(body, text); return; }
    }
  } catch (_) {
    if (key !== _s.key) return;
    msg = "Log unavailable";
  }
  body.textContent = msg;
}

async function _refreshEvents(runId, f) {
  try {
    const r = await f(`/api/sprints/dispatch/${encodeURIComponent(runId)}/events`);
    if (r.ok) _s.events = (await r.json()).events || [];
  } catch (_) { /* keep last good */ }
  const m = _el("run-events-mount");
  if (!m) return;
  const sig = JSON.stringify(_s.events);
  if (sig !== _s.evSig || !m.firstChild) { _s.evSig = sig; m.innerHTML = eventsHtml(_s.events); }
}

/** Called on every Run-view refresh with the live snapshot (carries dispatch.run_id). */
export async function runLogEventsUpdate(live, f = globalThis.fetch) {
  const runId = live && live.dispatch && live.dispatch.run_id;
  const logM = _el("run-log-mount");
  const evM = _el("run-events-mount");
  if (!runId) {
    _s.run = null; _s.runId = null; _s.target = null; _s.key = ""; _s.events = null; _s.evSig = "";
    _stopPolling();
    if (logM) logM.innerHTML = "";
    if (evM) evM.innerHTML = "";
    return;
  }
  if (_s.runId !== runId) { _s.runId = runId; _s.events = null; _s.evSig = ""; }
  try {
    const cs = globalThis.commanderStatus;
    if (cs && cs.dispatchRunCached) _s.run = (await cs.dispatchRunCached(runId)) || _s.run;
    else {
      const r = await f(`/api/sprints/dispatch/${encodeURIComponent(runId)}`);
      if (r.ok) _s.run = await r.json();
    }
  } catch (_) { /* keep last good */ }
  await _refreshEvents(runId, f);

  const target = logTarget(_s.run);
  if (target && !target.runId) target.runId = runId;
  const key = target ? `${target.runId}/${target.sprint}/${target.issue}/${target.agent}` : "";
  if (!target) {
    _s.target = null; _s.key = "";
    _stopPolling();
    if (logM) logM.innerHTML = "";
    return;
  }
  if (key !== _s.key || !(logM && logM.firstChild)) {
    _s.target = target; _s.key = key;
    target.project = (_s.run && _s.run.repo) || "";
    if (logM) logM.innerHTML = logTailShellHtml(target);
    pollTail(f);
  }
  if (!_s.timer) _s.timer = setInterval(() => pollTail(), POLL_MS);
}

/** Leaving the tab / hiding the shell: stop polling. */
export function runLogEventsStop() {
  _s.key = ""; _s.target = null;
  _stopPolling();
}

// ── Idle state ───────────────────────────────────────────────────────────────
let _idleSig = "";
export async function runIdleUpdate(project, f = globalThis.fetch) {
  runLogEventsStop();
  const m = _el("run-idle-mount");
  if (!m || !project) return;
  let idle = null;
  try {
    const r = await f(`/api/run/idle?project=${encodeURIComponent(project)}`);
    if (r.ok) idle = await r.json();
  } catch (_) { /* fall through to empty messages */ }
  const sig = JSON.stringify(idle);
  if (sig !== _idleSig || !m.firstChild) { _idleSig = sig; m.innerHTML = idleHtml(idle); }
  // The idle card carries the single empty message; drop the static duplicate.
  const dup = _el("smgmt-running-empty");
  if (dup) dup.style.display = "none";
}

export function runLogEventsInit(doc = globalThis.document) {
  if (!doc || doc.__runLogEventsInit) return;
  doc.__runLogEventsInit = true;
  doc.addEventListener("click", (e) => {
    const h = e.target.closest && e.target.closest('[data-ref="run.idle"] .run-idle-history');
    if (h) {
      e.preventDefault();
      if (typeof globalThis.projNavTop === "function") globalThis.projNavTop("history");
      return;
    }
    const b = e.target.closest && e.target.closest('[data-ref="run.idle"] .run-idle-run');
    if (b && !b.disabled && typeof globalThis.smgmtRunSprint === "function") {
      globalThis.smgmtRunSprint(b.dataset.label);
    }
  });
  doc.addEventListener("visibilitychange", () => {
    if (doc.hidden) runLogEventsStop();
  });
}
