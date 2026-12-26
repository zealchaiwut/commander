/* Run view live header (issue #2500). Selector: run.header.
 *
 * Pure derivation/render helpers plus a small DOM driver. Data comes from
 * GET /api/sprints/dispatch/{run_id}; Stop uses the existing stop endpoint,
 * Pause / Skip use the #2500 endpoints. Desktop, light theme, vanilla JS.
 */

import { providerPillHtml } from "../shared/provider-pill.js";
import { progressText } from "../shared/sprint-progress.js";
import { runLoadState, runPlaceholderHtml } from "./run-first-paint.js";
import { fmtDuration, childSprintLabel } from "./run-tickets.js";
import { fmtClock } from "./run-dates.js";

const _esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const ACTIVE = new Set(["queued", "running"]);
const STATUS_TEXT = {
  queued: "Queued", running: "Running", paused: "Paused", stopped: "Stopped",
  done: "Completed", failed: "Failed", interrupted: "Interrupted",
};
const SEG_COLOR = {
  done: "var(--green)", failed: "var(--red)", running: "var(--blue)", skipped: "var(--text-sub)", queued: "var(--border)",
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
  const t = String(v).trim();
  if (t.toLowerCase() === "autopilot") return "Started by Autopilot";
  return `Started by ${t.indexOf("claude-code") === 0 ? "Claude Code" : t}`;
}

/** "resumed after restart HH:MM" for a run auto-resumed after a restart (#3089); else "". */
export function resumedLabel(run) {
  if (!run || !run.resumed_from) return "";
  const t = fmtClock(run.resumed_at || run.started_at);
  return t ? `resumed after restart ${t}` : "resumed after restart";
}

export function isAutopilotRun(run) {
  return String((run && run.started_by) || "").trim().toLowerCase() === "autopilot";
}

/** Overnight retries as a number; 0 stays 0. */
export function retriesCount(run) {
  const n = Number(run && run.overnight_retries);
  return Number.isFinite(n) && n >= 0 ? n : 0;
}

/** The Overnight label applies only to overnight or queue runs (#2910). */
export function isOvernightRun(run) {
  const k = run && run.kind;
  return k === "overnight" || k === "queue";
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

/** Group widths in percent per state (done, failed, running, skipped, queued). */
export function segmentWidths(run) {
  const c = deriveCounters(run);
  const out = {};
  for (const k of ["done", "failed", "running", "skipped", "queued"]) {
    out[k] = c.total ? (c[k] / c.total) * 100 : 0;
  }
  return out;
}

/** "7 done · 2 failed · 1 running · 7 queued" (skipped only when non-zero). */
export function countsLine(run) {
  const c = deriveCounters(run);
  const parts = [`${c.done} done`, `${c.failed} failed`, `${c.running} running`];
  if (c.skipped) parts.push(`${c.skipped} skipped`);
  parts.push(`${c.queued} queued`);
  return parts.join(" · ");
}

const _ms = (iso) => { const t = Date.parse(iso || ""); return Number.isFinite(t) ? t : null; };

/** Elapsed seconds since started_at (to finished_at when the run ended); null if unknown. */
export function elapsedSeconds(run, now = Date.now()) {
  const t0 = _ms(run && run.started_at);
  if (t0 === null) return null;
  const t1 = _ms(run && run.finished_at) ?? now;
  return Math.max(0, (t1 - t0) / 1000);
}

/** Estimated remaining seconds: mean per-ticket duration so far x unfinished tickets; null if no history. */
export function remainingSeconds(run) {
  const per = {};
  for (const o of (run && run.outcomes) || []) {
    if (o && o.ok && Number.isFinite(Number(o.duration_s))) per[o.issue] = (per[o.issue] || 0) + Number(o.duration_s);
  }
  const vals = Object.values(per);
  if (!vals.length) return null;
  const c = deriveCounters(run);
  return (vals.reduce((a, b) => a + b, 0) / vals.length) * (c.running + c.queued);
}

/** "09:41" (Asia/Bangkok); "" when missing or unparseable. */
export function clockTime(iso) { return fmtClock(iso); }

/** Skip button text; names the running ticket. */
export function skipLabel(run) {
  return run && run.current_issue != null ? `Skip #${run.current_issue}` : "Skip current ticket";
}

/** "Sprint 1031" from "sprint-1031[.k]"; falls back to the raw label. */
export function sprintTitle(label) {
  const m = /^sprint-(\d+(?:\.\d+)?)$/.exec(label || "");
  return m ? `Sprint ${m[1]}` : String(label || "");
}

/** True only when the running-all payload reports at least one running sprint. */
export function runDotVisible(runningAll) {
  if (Array.isArray(runningAll)) return runningAll.length > 0;
  const list = runningAll && (runningAll.sprints || runningAll.running);
  return Array.isArray(list) && list.length > 0;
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

/** "done/total" from the server snapshot's `progress`; segment counts only as fallback (#2925). */
export function progressCount(run, c) {
  // Tickets only (#2996): wrap-up is never counted, so a 6-ticket sprint cannot read 1/7.
  if (run && (run.ticket_statuses || []).length) return `${c.done}/${c.total}`;
  return progressText(run, c);
}

// Sprint Executive Summary issue (#2958): link when created, error when it could not be.
export function summaryIssueHtml(run) {
  if (!run) return "";
  if (run.summary_issue_error) {
    return `<div class="run-hdr-error" data-ref="run.header.summary-error" role="alert">Sprint summary issue: ${_esc(run.summary_issue_error)}</div>`;
  }
  if (run.summary_issue_url) {
    return `<div class="run-hdr-note" data-ref="run.header.summary-link"><a href="${_esc(run.summary_issue_url)}" target="_blank" rel="noopener">Sprint summary #${_esc(run.summary_issue_number)}</a></div>`;
  }
  return "";
}

/** Sprint-level wrap-up failure (#2994): message plus a link to its log; "" when none. */
export function sprintFailureHtml(run) {
  const sf = run && run.sprint_failure;
  if (!sf || !sf.message) return "";
  const link = run.run_id && sf.log_path
    ? ` <a class="run-hdr-sf-log" data-ref="run.header.sprint-failure-log" target="_blank" rel="noopener" ` +
      `href="/api/sprints/dispatch/${encodeURIComponent(run.run_id)}/sprint-log">Log</a>` : "";
  const tests = Array.isArray(run.sprint_failure_tests) ? run.sprint_failure_tests : [];
  const list = tests.length
    ? `<ul class="run-hdr-sf-tests" data-ref="run.header.sprint-failure-tests">` +
      tests.slice(0, 20).map((t) => `<li class="mono">${_esc(t)}</li>`).join("") +
      (tests.length > 20 ? `<li>and ${tests.length - 20} more (see log)</li>` : "") + `</ul>` : "";
  return `<div class="run-hdr-error" data-ref="run.header.sprint-failure" role="alert">${_esc(sf.message)}${link}${list}</div>`;
}

export function runHeaderHtml(run, opts = {}) {
  const { busy = {}, error = "", stopping = false, queue = null } = opts;
  const queueText = overnightQueueLabel(queue);
  const c = deriveCounters(run);
  const st = controlStates(run, busy);
  const all = deriveSegments(run);
  const segs = ["done", "failed", "running", "skipped", "queued"].map((state) => {
    const items = all.filter((s) => (s.state in SEG_COLOR ? s.state : "queued") === state);
    if (!items.length) return "";
    const w = (items.length / all.length) * 100;
    return `<span class="run-hdr-group" data-state="${state}" data-width="${w.toFixed(2)}" ` +
      `style="display:flex;width:${w.toFixed(4)}%">` +
      items.map((s) => `<span class="run-hdr-seg" data-state="${_esc(s.state)}" data-issue="${_esc(s.issue)}" ` +
        `style="flex:1;background:${SEG_COLOR[state]}"></span>`).join("") + `</span>`;
  }).join("");
  const now = opts.now ?? Date.now();
  const el = run ? elapsedSeconds(run, now) : null;
  const rem = run && ACTIVE.has(run.status) ? remainingSeconds(run) : null;
  const started = run ? clockTime(run.started_at) : "";
  const child = run && c.failed ? childSprintLabel(run.sprint_label) : "";
  const label = run ? _esc(run.sprint_label || "") : "";
  const btn = (ref, text, s, extra = "") =>
    `<button class="btn run-hdr-btn" type="button" data-ref="${ref}" data-action="${ref.split(".").pop()}"` +
    `${s.disabled ? " disabled" : ""}${s.pressed ? ' aria-pressed="true"' : ""}${extra}>${text}</button>`;
  return `<section class="card run-hdr" data-ref="run.header">` +
    `<div class="run-hdr-top">` +
    `<span class="chip run-hdr-status" data-ref="run.header.status" data-status="${_esc(run ? run.status : "none")}">${_esc(runStatusLabel(run, stopping))}</span>` +
    `<h2 class="run-hdr-sprint" data-ref="run.header.sprint">${_esc(run ? sprintTitle(run.sprint_label) : "")}</h2>` +
    (run && ACTIVE.has(run.status) ? providerPillHtml(run.provider, "run.header.provider") : "") +
    (queueText ? `<span class="chip" data-ref="run.header.overnight-queue">${_esc(queueText)}</span>` : "") +
    (run ? `<span class="chip" data-ref="run.header.started-by">${_esc(startedByLabel(run))}${started ? (isAutopilotRun(run) ? ` ${_esc(started)}` : ` at ${_esc(started)}`) : ""}</span>` +
      (resumedLabel(run) ? `<span class="chip" data-ref="run.header.resumed">${_esc(resumedLabel(run))}</span>` : "") +
      (isOvernightRun(run) ? `<span class="chip" data-ref="run.header.retries">Overnight · retries used <b>${retriesCount(run)}</b></span>` : "") : "") +
    `<div class="run-hdr-controls">` +
    btn("run.header.pause", st.pause.pressed ? "Pausing after current ticket" : "Pause after current ticket", st.pause) +
    btn("run.header.skip", _esc(skipLabel(run)), st.skip) +
    btn("run.header.stop", "Stop", st.stop) +
    `</div></div>` +
    `<div class="run-hdr-barrow"><div class="run-hdr-bar" data-ref="run.header.progress">${segs}</div>` +
    `<span class="mono" data-ref="run.header.progress-count">${progressCount(run, c)}</span>` +
    (run && c.total ? `<span class="chip" data-ref="run.header.wrapup-chip">+ wrap-up</span>` : "") + `</div>` +
    `<div class="run-hdr-counters" data-ref="run.header.counters">${_esc(countsLine(run))}</div>` +
    (run ? `<div class="run-hdr-meta" data-ref="run.header.meta">` +
      (el !== null ? `<span data-ref="run.header.elapsed">Elapsed ${_esc(fmtDuration(Math.round(el / 60) * 60))}</span>` : "") +
      (rem !== null ? `<span data-ref="run.header.remaining">Est. remaining ~${_esc(fmtDuration(Math.round(rem / 60) * 60))}</span>` : "") +
      (run.sprint_branch ? `<span class="mono" data-ref="run.header.branch">${_esc(run.sprint_branch)}</span>` : "") +
      (run.run_id ? `<span class="mono" data-ref="run.header.run-id">${_esc(run.run_id)}</span>` : "") +
      `</div>` : "") +
    (child ? `<div class="run-hdr-note" data-ref="run.header.retry-note">Retry collects failed tickets into ${_esc(sprintTitle(child))} and runs after this sprint finishes.</div>` : "") +
    `<div class="run-hdr-error" data-ref="run.header.error" role="alert"${error ? "" : " hidden"}>${_esc(error)}</div>` +
    sprintFailureHtml(run) +
    summaryIssueHtml(run) +
    `</section>`;
}

// ── DOM driver ───────────────────────────────────────────────────────────────
const _s = { queue: null, run: null, busy: {}, error: "", stopping: false, runId: null, pending: false };

function _mount() {
  return typeof document !== "undefined" ? document.getElementById("run-header-mount") : null;
}

function _paint() {
  const m = _mount();
  if (!m) return;
  m.innerHTML = runPlaceholderHtml(_s.pending ? "loading" : runLoadState(), "header") ?? runHeaderHtml(_s.run, _s);
}

async function _fetchRun(runId, f = globalThis.fetch) {
  const r = await f(`/api/sprints/dispatch/${encodeURIComponent(runId)}`);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

/** Called on every Run-view refresh with the live snapshot (carries dispatch.run_id). */
export async function runHeaderUpdate(live, f = globalThis.fetch) {
  const cs = globalThis.commanderStatus;
  const st = cs && cs.getLatest ? cs.getLatest() : null;
  _s.queue = (st && st.overnight_queue) || null;
  const runId = live && live.dispatch && live.dispatch.run_id;
  if (runLoadState() !== "ready") { _paint(); return; }
  if (!runId) {
    _s.run = null; _s.runId = null; _s.stopping = false;
    _paint();
    return;
  }
  _s.runId = runId;
  _s.pending = !_s.run; // keep the skeleton until the first run payload lands
  if (_s.pending) _paint();
  try {
    _s.run = (cs && cs.dispatchRunCached) ? ((await cs.dispatchRunCached(runId)) || _s.run) : await _fetchRun(runId, f);
    if (_s.run && !ACTIVE.has(_s.run.status)) _s.stopping = false;
  } catch (_) { /* keep last good state */ }
  _s.pending = false;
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
  const cs = globalThis.commanderStatus;
  if (cs && cs.onError) cs.onError(() => _paint());
  doc.addEventListener("click", (e) => {
    if (e.target.closest && e.target.closest(".run-retry-load") && cs && cs.refresh) cs.refresh();
  });
  doc.addEventListener("click", (e) => {
    const b = e.target.closest && e.target.closest('[data-ref="run.header"] .run-hdr-btn');
    if (b && !b.disabled) runHeaderAction(b.dataset.action);
  });
  _paint();
}
