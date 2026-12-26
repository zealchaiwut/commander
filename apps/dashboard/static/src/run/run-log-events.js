/* Run view log tail + events timeline + idle state (issue #2502).
 * Selectors: run.log-tail, run.events, run.idle.
 *
 * Log tail: GET /api/sprints/dispatch/{run_id}/log (#2909), polled while a run is
 * active. Events: GET /api/sprints/dispatch/{run_id}/events. Idle state:
 * GET /api/run/idle. Desktop (>=1280px), light theme apart from the dark log.
 */

import { hasStreamJson, feedBodyHtml, feedToggleHtml, isRaw, feedInit } from "./activity-feed.js";
import { fmtClock, fmtDate } from "./run-dates.js";
import { runIdleSkeletonHtml } from "./run-first-paint.js";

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

export function fmtEventTime(iso) { return fmtClock(iso); }

const REASON_MAX = 120;

/** Ticket number for an event: explicit `issue`, else a leading "#N" in the message; null if none. */
export function eventTicket(e) {
  if (e && e.issue != null && e.issue !== "") return Number(e.issue);
  const m = /^\s*#(\d+)\b/.exec((e && e.message) || "");
  return m ? Number(m[1]) : null;
}

/** Raw event text (what "details" reveals); "" when there is none. */
export function eventRaw(e) {
  return String((e && (e.raw != null ? e.raw : e.message)) || "").trim();
}

/** Short reason: summary field, else first line of the text, ticket prefix dropped, truncated. */
export function eventReason(e) {
  const type = EVENT_LABEL[e.type] ? e.type : "failure";
  let r = e.summary ? String(e.summary) : type === "dispatched" ? (e.dispatcher || "unknown") : eventRaw(e);
  r = (r.split(/\r?\n/).find((l) => l.trim()) || "").trim();
  if (!e.summary) r = r.replace(/^#\d+\s*/, "");
  return r.length > REASON_MAX ? r.slice(0, REASON_MAX - 1) + "\u2026" : r;
}

/** Stable key so open state survives re-renders and new events arriving. */
export function eventKey(e) { return `${e.type}|${e.at}|${e.message || ""}|${e.dispatcher || ""}`; }

const _open = new Set();

export function eventRowHtml(e, isOpen = _open.has(eventKey(e))) {
  const type = EVENT_LABEL[e.type] ? e.type : "failure";
  const tk = eventTicket(e);
  const raw = eventRaw(e);
  const key = _esc(eventKey(e));
  const btn = raw
    ? `<button type="button" class="btn sm run-ev-toggle" aria-expanded="${isOpen}" data-ev-key="${key}" style="margin-left:auto;flex:none">details</button>`
    : "";
  const panel = raw && isOpen
    ? `<pre class="run-ev-raw mono" style="margin:0;padding:6px 16px 8px 16px;white-space:pre-wrap;font-size:12px;color:var(--text-sub)">${_esc(raw)}</pre>`
    : "";
  const sep = `<span style="color:var(--text-sub)">\u00b7</span>`;
  const time = fmtEventTime(e.at);
  const timeHtml = time ? `<span class="mono run-ev-time" style="color:var(--text-sub);flex:none">${_esc(time)}</span>${sep}` : "";
  const open = `<div class="run-ev-item" data-event-type="${_esc(type)}">` +
    `<div class="row run-ev-row" style="display:flex;align-items:center;gap:8px;padding:6px 16px;white-space:nowrap;overflow:hidden">`;
  if (type === "dispatched") {
    return open + timeHtml +
      `<span class="run-ev-detail" style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--text)">${_esc(EVENT_LABEL[type])} ${_esc(eventReason(e))}</span>${btn}</div>${panel}</div>`;
  }
  return open + timeHtml +
    `<span class="st run-ev-type" style="flex:none;${EVENT_STYLE[type]}">${_esc(EVENT_LABEL[type])}</span>${sep}` +
    (tk != null ? `<span class="mono run-ev-ticket" style="flex:none">#${_esc(tk)}</span>${sep}` : "") +
    `<span class="run-ev-detail" style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${_esc(eventReason(e))}</span>${btn}</div>${panel}</div>`;
}

export function eventsHtml(events) {
  const list = events && events.length
    ? events.map((e) => eventRowHtml(e)).join("")
    : `<div class="row run-ev-empty" style="padding:12px 16px;color:var(--text-sub)">No events yet</div>`;
  return `<section class="card" data-ref="run.events" style="margin-bottom:12px;background:var(--surface);border:1px solid var(--border);border-radius:10px">` +
    `<div style="padding:12px 16px"><b>Events</b></div>${list}</section>`;
}

/** Shell for the log panel. Log text is set via textContent, never innerHTML. */
export function logTailShellHtml(target) {
  return `<section class="card" data-ref="run.log-tail" style="margin-bottom:12px;background:var(--surface);border:1px solid var(--border);border-radius:10px">` +
    `<div style="display:flex;align-items:center;gap:8px;padding:12px 16px"><b>Now</b>` +
    `<span class="mono" style="color:var(--text-sub);font-size:12px">#${_esc(target.issue)} · ${_esc(target.agent)}</span>` +
    `<span class="run-log-toggle" style="margin-left:auto">${feedToggleHtml(isRaw())}</span>` +
    `<a class="btn sm run-log-full" href="${_esc(fullLogUrl(target))}" data-lv-open="${_esc(target.issue)}" data-lv-run="${_esc(target.runId)}" data-lv-step="${_esc(target.agent)}">Full log</a></div>` +
    `<pre class="run-log-body mono" style="margin:0;height:260px;overflow:auto;padding:12px 16px;background:var(--surface-2);color:var(--text);` +
    `font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;white-space:pre-wrap;border-radius:0 0 10px 10px"></pre></section>`;
}

let _lastLog = null;

/** Write the log into the body (activity feed, or raw lines) honouring auto-follow. */
export function applyLogText(body, text) {
  const was = isAtBottom(body);
  _lastLog = text;
  if (isRaw() || !hasStreamJson(text)) body.textContent = text; // plain logs show verbatim
  else body.innerHTML = feedBodyHtml(text, false);
  const top = nextScrollTop(was, body.scrollHeight);
  if (top !== null) body.scrollTop = top;
}

/** "21 Dec 05:49" or relative under 24 h (Asia/Bangkok); "" when unparseable. */
export function fmtLastRun(iso, now = Date.now()) { return fmtDate(iso, now); }

const _CHIP = {
  failed: "background:#FEE2E2;color:#991B1B", done: "background:#DCFCE7;color:#166534",
  complete: "background:#DCFCE7;color:#166534", completed: "background:#DCFCE7;color:#166534",
  running: "background:#DBEAFE;color:#1E40AF", paused: "background:#FEF3C7;color:#92400E",
};

/** "sprint-41" -> "Sprint 41"; other labels unchanged. */
export function prettySprint(label) {
  const m = /^sprint[-\s]*(\d+(?:\.\d+)*)$/i.exec(String(label || "").trim());
  return m ? `Sprint ${m[1]}` : String(label || "");
}

/** Drop a repeated leading role word ("reviewer reviewer produced…" -> "reviewer produced…"). */
export function dedupeRole(reason) {
  return String(reason || "").replace(/^\s*(\w+)(?:\s*:)?\s+\1\b/i, "$1");
}

export function idleHtml(idle, now = Date.now()) {
  const last = idle && idle.last_run;
  const next = idle && idle.next_sprint;
  let lastHtml = "";
  if (last) {
    const when = fmtLastRun(last.finished_at, now);
    lastHtml = `<div data-ref="run.idle.last">Last run <span class="chip" data-status="${_esc(last.status)}" style="${_CHIP[String(last.status).toLowerCase()] || ""}">${_esc(last.status)}</span> ` +
      `<span class="mono">${_esc(prettySprint(last.sprint_label))}</span> ` +
      (last.reason ? `<span data-ref="run.idle.reason">: ${_esc(dedupeRole(last.reason))}</span> ` : "") +
      `<span style="color:var(--text-sub)">${when ? `finished ${_esc(when)}` : "not finished"}</span> ` +
      `<a href="#" class="run-idle-history" data-ref="run.idle.history-link" data-label="${_esc(last.sprint_label || "")}">View in History</a></div>`;
  }
  const num = next ? String(next.label || "").match(/(\d+)\s*$/) : null;
  const runText = next ? `▶ Run Sprint ${num ? num[1] : _esc(next.label)}` : "";
  const actions = `<div class="run-idle-actions" data-ref="run.idle.actions" style="display:flex;gap:8px;flex-wrap:wrap">` +
    `<button class="btn sm run-idle-plan" type="button" data-ref="run.idle.plan">Go to Plan</button>` +
    (next ? `<button class="btn sm pri run-idle-run" type="button" data-ref="run.idle.next" data-label="${_esc(next.label)}">${runText}</button>` : "") +
    `</div>`;
  return `<section class="card" data-ref="run.idle" style="padding:16px;display:grid;gap:10px;background:var(--surface);border:1px solid var(--border);border-radius:10px">` +
    `<p class="smgmt-running-empty-title" data-ref="run.idle.empty" style="margin:0">No sprint is running</p>${lastHtml}${actions}</section>`;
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
  if (!m.firstChild) m.innerHTML = runIdleSkeletonHtml(); // only while the request is in flight
  let idle = null;
  try {
    const r = await f(`/api/run/idle?project=${encodeURIComponent(project)}`);
    if (r.ok) idle = await r.json();
  } catch (_) { /* fall through to empty messages */ }
  const last = idle && idle.last_run;
  if (idle && (idle.running || (last && last.status === "running"))) {
    m.innerHTML = "";
    _idleSig = "";
    const label = idle.sprint_label || (last && last.sprint_label);
    if (label && typeof globalThis._smgmtAdoptRunning === "function") globalThis._smgmtAdoptRunning(label);
    return;
  }
  const sig = JSON.stringify(idle);
  if (sig !== _idleSig || !m.firstChild || m.querySelector(".run-skeleton")) { _idleSig = sig; m.innerHTML = idleHtml(idle); }
}

export function runLogEventsInit(doc = globalThis.document) {
  if (!doc || doc.__runLogEventsInit) return;
  doc.__runLogEventsInit = true;
  feedInit(doc, () => {
    const body = _el("run-log-mount") && _el("run-log-mount").querySelector(".run-log-body");
    const btn = _el("run-log-mount") && _el("run-log-mount").querySelector(".run-log-toggle");
    if (btn) btn.innerHTML = feedToggleHtml(isRaw());
    if (body && _lastLog != null) applyLogText(body, _lastLog);
    if (typeof globalThis.__fdRepaint === "function") globalThis.__fdRepaint();
  });
  doc.addEventListener("click", (e) => {
    const t = e.target.closest && e.target.closest(".run-ev-toggle");
    if (t) {
      const k = t.dataset.evKey;
      if (_open.has(k)) _open.delete(k); else _open.add(k);
      const m = _el("run-events-mount");
      if (m) {
        m.innerHTML = eventsHtml(_s.events);
        _s.evSig = JSON.stringify(_s.events);
        const again = [...m.querySelectorAll(".run-ev-toggle")].find((b) => b.dataset.evKey === k);
        if (again) again.focus(); // keep keyboard position after re-render
      }
      return;
    }
    const h = e.target.closest && e.target.closest('[data-ref="run.idle"] .run-idle-history');
    if (h) {
      e.preventDefault();
      if (typeof globalThis.projNavTop === "function") globalThis.projNavTop("history");
      return;
    }
    if (e.target.closest && e.target.closest('[data-ref="run.idle"] .run-idle-plan')) {
      if (typeof globalThis.projNavTop === "function") globalThis.projNavTop("plan");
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
