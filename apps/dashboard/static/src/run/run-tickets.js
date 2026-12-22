/* Run view ticket list (issue #2501). Selector: run.tickets.
 *
 * Pure derivation/render helpers plus a small DOM driver. Data comes from
 * GET /api/sprints/dispatch/{run_id} (same snapshot as the run header);
 * Retry posts to /api/sprints/{label}/retry-child. Desktop, light theme.
 */

import { repairsFor, repairsHtml, getActions, onRepairsChange } from "./autopilot-banner.js";
import { runLoadState, runPlaceholderHtml } from "./run-first-paint.js";
import { parseFailure } from "../sprint-board/failure-drawer.js";

const _esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const STEPS = ["coder", "tester"];

/** "4m 12s" / "45s" / "1h 3m"; "" for missing. */
export function fmtDuration(sec) {
  const n = Number(sec);
  if (sec === null || sec === undefined || !Number.isFinite(n) || n < 0) return "";
  const s = Math.round(n);
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m ${s % 60}s`;
  return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;
}

/** Child sprint the next retry lands in: `sprint-N.k` (parent N, next index k). */
export function childSprintLabel(sprintLabel) {
  const m = /^(sprint-\d+)(?:\.(\d+))?$/.exec(sprintLabel || "");
  if (!m) return "";
  return `${m[1]}.${m[2] ? Number(m[2]) + 1 : 1}`;
}

function _failureReason(run, issue) {
  const o = (run.outcomes || []).filter((x) => x.issue === issue && !x.ok).pop();
  // A sprint-level failure (#2994) is not this ticket's reason.
  const text = String((o && o.detail) || (run.sprint_failure ? "" : run.error) || "").trim();
  return text || "Step failed";
}

/** One-line failure summary: `step · category · first failing test` (parts omitted when unknown). */
export function failureSummary(step, reason) {
  const { chips, items } = parseFailure(reason, "");
  const cat = chips[0] === "tests_failed" || (!chips.length && items.length) ? "test failure"
    : chips[0] ? chips[0].replace(/[_-]+/g, " ") : "failure";
  const test = items[0] ? items[0].split("::").pop() : "";
  return [step, cat, test].filter(Boolean).join(" · ");
}

/** One view-model row per ticket, in run order. Exactly one row may be current. */
export function deriveRows(run) {
  if (!run) return [];
  const statuses = run.ticket_statuses || [];
  const titles = run.ticket_titles || {};
  let currentTaken = false;
  return statuses.map((t) => {
    const outs = (run.outcomes || []).filter((o) => o.issue === t.issue);
    const steps = STEPS.map((name) => {
      const done = outs.filter((o) => o.step === name).pop();
      if (done) return { name, state: done.ok ? "ok" : "failed", duration: done.duration_s };
      return { name, state: "pending" };
    });
    const row = {
      issue: t.issue, title: titles[String(t.issue)] || "", size: (run.ticket_sizes || {})[String(t.issue)] || "", status: t.status, steps,
      failed: t.status === "failed", current: false, currentStep: null,
      startedAt: null, reason: "", failedStep: null, summary: "", retryQueued: "",
    };
    const failedOuts = outs.filter((o) => !o.ok);
    if (t.status === "queued" && failedOuts.length) {
      // Reset after a failure and waiting for its next attempt: N = failed attempts so far.
      row.retryQueued = `retry queued (${failedOuts.length}.1)`;
    }
    if (t.status === "running" && !currentTaken) {
      currentTaken = true;
      row.current = true;
      row.currentStep = run.current_step || null;
      row.startedAt = run.step_started_at || null;
      const s = steps.find((x) => x.name === row.currentStep);
      if (s) s.state = "running";
    }
    if (row.failed) {
      row.reason = _failureReason(run, t.issue);
      // run.failed_step is the sprint's wrap-up step when sprint_failure is set (#2994).
      row.failedStep = (run.sprint_failure ? null : run.failed_step) ||
        ((steps.find((x) => x.state === "failed") || {}).name) || "coder";
      const s = steps.find((x) => x.name === row.failedStep);
      if (s) s.state = "failed";
      row.summary = failureSummary(row.failedStep, row.reason);
    }
    return row;
  });
}

const SIZE_EST_S = { XS: 180, S: 300, M: 900, L: 1800, XL: 2700 }; // CLAUDE.md size scale

/** Thin timing bar: estimate envelope (from size) with the actual (coder+tester) fill. "" when neither is known. */
export function timingBarHtml(r) {
  const actual = (r.steps || []).reduce((a, s) => a + (Number(s.duration) > 0 ? Number(s.duration) : 0), 0);
  const est = SIZE_EST_S[String(r.size || "").toUpperCase()] || 0;
  if (!est && !actual) return "";
  const max = Math.max(est, actual);
  const estPct = est ? (est / max * 100) : 0;
  const actPct = actual / max * 100;
  const over = est && actual > est;
  return `<span class="run-tk-bar" data-ref="run.ticket-timing" data-est="${est}" data-actual="${Math.round(actual)}" ` +
    `style="position:relative;display:inline-block;width:96px;height:6px;flex:none">` +
    (est ? `<span class="run-tk-bar-est" style="position:absolute;left:0;top:0;height:100%;width:${estPct.toFixed(1)}%;background:var(--surface-2);border:1px solid var(--border);box-sizing:border-box;border-radius:3px"></span>` : "") +
    (actual ? `<span class="run-tk-bar-act" style="position:absolute;left:0;top:1px;height:4px;width:${actPct.toFixed(1)}%;background:${r.failed || over ? "var(--red)" : "var(--blue)"};border-radius:2px"></span>` : "") +
    `</span>`;
}

/** Sprint wrap-up (docs + review + full suite): never a ticket. Null when the run has no tickets. */
export function deriveWrapUp(run) {
  if (!run || !(run.ticket_statuses || []).length) return null;
  const outs = (run.outcomes || []).filter((o) => o.step === "reviewer" || o.step === "documentor");
  const ticketsDone = run.ticket_statuses.every((t) => t.status === "done" || t.status === "skipped");
  let status = "queued";
  if (run.sprint_failure) status = "failed";
  else if (run.status === "done") status = "done";
  else if (ticketsDone && run.status === "running") status = "running";
  const dur = outs.reduce((a, o) => a + (Number(o.duration_s) > 0 ? Number(o.duration_s) : 0), 0);
  return { status, duration: dur || null, message: run.sprint_failure ? String(run.sprint_failure.message || "") : "" };
}

export function wrapUpRowHtml(w, repairs = "") {
  if (!w) return "";
  const icon = w.status === "done" ? "✓" : w.status === "failed" ? "✕" : w.status === "running" ? "●" : "○";
  const color = w.status === "done" ? "var(--green)" : w.status === "failed" ? "var(--red)" : w.status === "running" ? "var(--blue)" : "var(--text-sub)";
  const d = fmtDuration(w.duration);
  return `<div class="run-tk-wrapup" data-ref="run.wrapup-row" data-status="${_esc(w.status)}" ` +
    `style="display:flex;align-items:center;gap:10px;padding:8px 16px;border-top:1px solid var(--border)">` +
    `<span style="color:${color};font-weight:700">${icon}</span>` +
    `<div style="flex:1;min-width:0"><span class="run-tk-title">Sprint wrap-up</span> ` +
    `<span style="color:var(--text-sub);font-size:12px">docs · review · full suite</span>` +
    (w.message ? `<div style="font-size:12px;color:var(--red)">${_esc(w.message)}</div>` : "") + repairs + `</div>` +
    `<span class="run-tk-status">${_esc(w.status)}${d ? ` · ${_esc(d)}` : ""}</span></div>`;
}

const CHIP = {
  ok: "background:var(--green-bg);color:var(--green)", failed: "background:var(--red-bg);color:var(--red)",
  running: "background:var(--blue-bg);color:var(--blue)", pending: "background:var(--surface-2);color:var(--text-sub)",
};
const MARK = { ok: "✓", failed: "✕", running: "●", pending: "○" };

function _chip(step, startedAt, nowMs) {
  let extra = "";
  if (step.state === "running") {
    const t = startedAt ? (nowMs - Date.parse(startedAt)) / 1000 : NaN;
    extra = ` <span class="run-tk-timer" data-started="${_esc(startedAt || "")}">${_esc(fmtDuration(Math.max(0, t)))}</span>`;
  } else if (step.state === "ok") {
    const d = fmtDuration(step.duration);
    if (d) extra = ` ${_esc(d)}`;
  }
  return `<span class="st run-tk-step" data-step="${step.name}" data-state="${step.state}" ` +
    `style="${CHIP[step.state]}">${step.name} ${MARK[step.state]}${extra}</span>`;
}

/** Proportional per-step bar; "" when no step has a duration (never render 0s). */
export function timelineHtml(steps) {
  const segs = (steps || []).filter((s) => Number(s.duration) > 0);
  if (!segs.length) return "";
  const total = segs.reduce((a, s) => a + Number(s.duration), 0);
  const parts = segs.map((s) =>
    `<span class="run-tk-seg" data-step="${_esc(s.name)}" style="width:${(Number(s.duration) / total * 100).toFixed(1)}%;` +
    `background:${s.state === "failed" ? "var(--red)" : "var(--blue)"}"></span>`).join("");
  return `<div class="run-tk-timeline" data-ref="run.timeline" style="display:flex;height:4px;border-radius:2px;overflow:hidden;gap:1px;margin-top:4px">${parts}</div>`;
}

export function rowHtml(r, opts = {}) {
  const { logAttrs = "", retry = {}, nowMs = Date.now(), compact = false, repairs = "" } = opts;
  const icon = r.failed ? "✕" : r.status === "done" ? "✓" : r.status === "skipped" ? "–"
    : r.current ? "●" : "○";
  const iconColor = r.failed ? "var(--red)" : r.status === "done" ? "var(--green)" : r.current ? "var(--blue)" : "var(--text-sub)";
  const attrs = (r.failed ? ' data-ref="run.failure-row"' : r.current ? ' data-ref="run.current-row"' : "") +
    ` data-issue="${_esc(r.issue)}" data-status="${_esc(r.status)}"`;
  const style = r.failed ? "background:var(--red-bg)" : r.current ? "background:var(--blue-bg);box-shadow:inset 3px 0 0 var(--blue)" : "";
  const chips = r.retryQueued ? "" : r.steps.map((s) => _chip(s, r.startedAt, nowMs)).join("");
  const sizeChip = r.size ? `<span class="chip run-tk-size" data-ref="run.ticket-size">${_esc(r.size)}</span>` : "";
  const title = `<span class="run-tk-title" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis${r.current ? ";font-weight:600" : ""}">${_esc(r.title || `Ticket #${r.issue}`)}</span>${sizeChip}`;
  let body;
  if (compact) {
    body = `<div style="flex:1;min-width:0">${title}${repairs}</div><span class="run-tk-status" data-ref="run.ticket-status">${_esc(r.retryQueued || r.status)}</span>${chips}${timingBarHtml(r)}`;
  } else if (r.failed) {
    body = `<div style="flex:1;min-width:0">${title}` +
      `<div class="run-tk-reason" title="${_esc(r.summary)}" style="font-size:12px;color:var(--red);margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${_esc(r.summary)}</div>` +
      (retry.error ? `<div class="run-tk-error" role="alert" style="font-size:12px;color:var(--red);margin-top:2px">${_esc(retry.error)}</div>` : "") +
      `${repairs}</div>${chips}${timingBarHtml(r)}` +
      `<a class="btn sm run-tk-log" href="#" ${logAttrs}>Log</a>` +
      `<button class="btn sm pri run-tk-retry" type="button" data-action="retry" data-issue="${_esc(r.issue)}"` +
      `${retry.pending ? " disabled" : ""}>${retry.pending ? "Retrying…" : "Retry"}</button>`;
  } else {
    const rq = r.retryQueued ? `<span class="run-tk-status run-tk-retry-queued" data-ref="run.ticket-status">${_esc(r.retryQueued)}</span>` : "";
    body = `<div style="flex:1;min-width:0">${title}${repairs}</div>${rq}${chips}${timingBarHtml(r)}`;
  }
  const cls = "row run-tk-row" + (compact ? " run-tk-compact" : "") + (r.current ? " run-tk-current" : "") + (r.failed ? " run-tk-failed" : "");
  return `<div class="${cls}"${attrs} style="display:flex;align-items:center;gap:10px;padding:${compact ? "5px 16px" : "8px 16px"};${style}">` +
    `<span style="color:${iconColor};font-weight:700">${icon}</span>` +
    `<span class="mono" style="color:var(--text-sub)">#${_esc(r.issue)}</span>${body}</div>`;
}

const FILTERS = ["all", "failed", "queued"];
const COLLAPSE_MIN = 2;
const QUEUED_EXPAND_MAX = 20; // queued tickets listed in full up to this many (#2910)

/** Counts + group split used by filters and collapsed groups. */
export function groupRows(rows) {
  return {
    failed: rows.filter((r) => r.failed),
    done: rows.filter((r) => r.status === "done"),
    queued: rows.filter((r) => r.status === "queued"),
  };
}

function _range(rows) {
  const ns = rows.map((r) => r.issue);
  return ns.length > 1 ? `#${Math.min(...ns)} to #${Math.max(...ns)}` : `#${ns[0]}`;
}

export function runTicketsHtml(run, opts = {}) {
  const rows = deriveRows(run);
  const child = childSprintLabel(run && run.sprint_label);
  const retryState = opts.retry || {};
  const filter = FILTERS.includes(opts.filter) ? opts.filter : "all";
  const expanded = opts.expanded || {};
  const g = groupRows(rows);
  const ap = { project: run && run.repo ? String(run.repo).split("/").pop() : "", sprint: run && run.sprint_label };
  const matches = (a) => !a.project || String(a.project).split("/").pop() === ap.project;
  const acts = (opts.repairs || []).filter(matches);
  const one = (r) => rowHtml(r, {
    repairs: repairsHtml(repairsFor(acts, { project: undefined, sprint: ap.sprint, ticket: r.issue })),
    retry: retryState[r.issue] || {}, nowMs: opts.nowMs,
    logAttrs: opts.logAttrs ? opts.logAttrs(r) : "",
  });
  let list = "";
  if (!rows.length) {
    list = `<div class="row" style="padding:12px 16px;color:var(--text-sub)">No tickets</div>`;
  } else if (filter === "failed") {
    list = g.failed.map(one).join("") || `<div class="row" style="padding:12px 16px;color:var(--text-sub)">No failed tickets</div>`;
  } else if (filter === "queued") {
    list = g.queued.map(one).join("") || `<div class="row" style="padding:12px 16px;color:var(--text-sub)">No queued tickets</div>`;
  } else {
    const groupRow = (key, label, grp) =>
      `<div class="row run-tk-group" data-group="${key}" style="display:flex;gap:10px;padding:8px 16px;color:var(--text-muted)">` +
      `<span class="mono">${_range(grp)}</span><span>${label}</span>` +
      `<button class="btn sm run-tk-expand" type="button" data-group="${key}" style="margin-left:auto">Expand</button></div>`;
    list = rows.map((r) => {
      if (r.status === "done" && g.done.length >= COLLAPSE_MIN && !expanded.done) {
        return r === g.done[0] ? groupRow("done", `${g.done.length} done`, g.done) : "";
      }
      if (r.status === "queued" && g.queued.length > QUEUED_EXPAND_MAX && !expanded.queued) {
        const idx = g.queued.indexOf(r);
        if (idx < QUEUED_EXPAND_MAX) return one(r);
        if (idx > QUEUED_EXPAND_MAX) return "";
        const rest = g.queued.slice(QUEUED_EXPAND_MAX);
        return groupRow("queued", `${rest.length} more queued`, rest);
      }
      return one(r);
    }).join("");
  }
  const pill = (key, label, n) =>
    `<button class="btn sm run-tk-filter${filter === key ? " pri" : ""}" type="button" data-filter="${key}" aria-pressed="${filter === key}">` +
    `${label}${n === null ? "" : ` <span class="run-tk-count">${n}</span>`}</button>`;
  const note = child
    ? `Retry collects failed tickets into <b style="color:var(--text)">${_esc(child)}</b>. It runs after this sprint finishes, or right away if nothing else is running.`
    : "Retry collects failed tickets into a child sprint.";
  return `<section class="card" data-ref="run.tickets" style="margin-bottom:12px;background:var(--surface);border:1px solid var(--border);border-radius:10px">` +
    `<div style="display:flex;align-items:center;gap:8px;padding:12px 16px"><b>Tickets</b>` +
    `<span style="margin-left:auto;display:flex;gap:6px" data-ref="run.filters">${pill("all", "All", null)}${pill("failed", "Failed", g.failed.length)}${pill("queued", "Queued", g.queued.length)}</span></div>${list}${filter === "all" ? wrapUpRowHtml(deriveWrapUp(run), repairsHtml(repairsFor(acts, { project: undefined, sprint: ap.sprint, ticket: null }))) : ""}` +
    `<div data-ref="run.child-retry-note" style="padding:10px 16px;border-top:1px solid var(--border);background:var(--surface-2);border-radius:0 0 10px 10px;color:var(--text-muted);font-size:12px">${note}</div>` +
    `</section>`;
}

// ── DOM driver ───────────────────────────────────────────────────────────────
const _s = { run: null, retry: {}, timer: null, filter: "all", expanded: {}, pending: false };

function _mount() {
  return typeof document !== "undefined" ? document.getElementById("run-tickets-mount") : null;
}

function _paint() {
  const m = _mount();
  const ph = m && runPlaceholderHtml(_s.pending ? "loading" : runLoadState(), "tickets");
  if (m && ph !== null) { m.innerHTML = ph; _syncTimer(); return; }
  if (m) m.innerHTML = runTicketsHtml(_s.run, {
    retry: _s.retry, filter: _s.filter, expanded: _s.expanded, repairs: getActions(),
    logAttrs: (r) => {
      const run = _s.run || {};
      return `data-fd-log="${_esc(r.issue)}" data-fd-sprint="${_esc(run.sprint_label || "")}" ` +
        `data-fd-status="${_esc(r.status)}" data-fd-project="${_esc(run.repo || "")}" data-fd-title="${_esc(r.title || "")}" data-fd-reason="${_esc(r.reason || "")}"`;
    },
  });
  _syncTimer();
}

function _tick() {
  const m = _mount();
  if (!m) return;
  m.querySelectorAll(".run-tk-timer").forEach((el) => {
    const t0 = Date.parse(el.dataset.started);
    if (Number.isFinite(t0)) el.textContent = fmtDuration(Math.max(0, (Date.now() - t0) / 1000));
  });
}

/** Timer runs only while a step is running; cleared when it ends. */
function _syncTimer() {
  const m = _mount();
  const live = !!(m && m.querySelector(".run-tk-timer"));
  if (live && !_s.timer) _s.timer = setInterval(_tick, 1000);
  else if (!live && _s.timer) { clearInterval(_s.timer); _s.timer = null; }
}

export async function runTicketsUpdate(live, f = globalThis.fetch) {
  const runId = live && live.dispatch && live.dispatch.run_id;
  if (runLoadState() !== "ready") { _paint(); return; }
  if (!runId) { _s.run = null; _paint(); return; }
  _s.pending = !_s.run; // keep the skeleton until the first run payload lands
  if (_s.pending) _paint();
  try {
    const cs = globalThis.commanderStatus;
    if (cs && cs.dispatchRunCached) _s.run = (await cs.dispatchRunCached(runId)) || _s.run;
    else {
      const r = await f(`/api/sprints/dispatch/${encodeURIComponent(runId)}`);
      if (r.ok) _s.run = await r.json();
    }
  } catch (_) { /* keep last good state */ }
  _s.pending = false;
  _paint();
}

/* Plan tab (#2911): a running sprint's row expands to the same ticket list.
 * Reuses runTicketsHtml; last snapshot per run is cached so board re-renders
 * paint instantly, then refresh from the dispatch snapshot. */
const _planRuns = new Map();

export function planRunTicketsHtml(run) {
  const rows = deriveRows(run);
  const list = rows.length
    ? rows.map((r) => rowHtml(r, { compact: true })).join("")
    : `<div class="row run-tk-empty" data-ref="plan.running-tickets.empty" style="padding:12px 16px;color:var(--text-sub)">No tickets</div>`;
  return `<div class="run-tk-compact-list" data-ref="run.tickets" data-variant="compact">${list}</div>`;
}

/** Expanded plan rows, by sprint label; survives board re-renders. */
const _planExpanded = new Set();
export const planIsExpanded = (label) => _planExpanded.has(label);

export function planToggleExpanded(label, root = globalThis.document) {
  if (_planExpanded.has(label)) _planExpanded.delete(label); else _planExpanded.add(label);
  const open = _planExpanded.has(label);
  const q = (sel) => root && root.querySelector ? [...root.querySelectorAll(sel)] : [];
  const esc = (v) => String(v).replace(/"/g, '\\"');
  q(`[data-expand-toggle="${esc(label)}"]`).forEach((b) => b.setAttribute("aria-expanded", String(open)));
  q(`[data-ref="plan.running-tickets"][data-label="${esc(label)}"]`).forEach((m) => { m.hidden = !open; });
  if (open) planRunTicketsFill(root);
  return open;
}

let _planSub = false;
/** Re-render expanded mounts whenever the shared poller delivers a snapshot. */
export function planRunTicketsSubscribe() {
  const cs = globalThis.commanderStatus;
  if (_planSub || !cs || !cs.subscribe) return;
  _planSub = true;
  cs.subscribe(() => { planRunTicketsFill(); });
}

/** Fill every `[data-ref="plan.running-tickets"]` mount under `root`. */
export async function planRunTicketsFill(root = globalThis.document, f = globalThis.fetch) {
  if (!root || !root.querySelectorAll) return;
  const mounts = [...root.querySelectorAll('[data-ref="plan.running-tickets"]')]
    .filter((m) => !m.hidden);
  await Promise.all(mounts.map(async (m) => {
    const id = m.dataset.runId;
    if (!id) { m.innerHTML = planRunTicketsHtml(null); return; }
    if (_planRuns.has(id)) m.innerHTML = planRunTicketsHtml(_planRuns.get(id));
    try {
      const cs = globalThis.commanderStatus;
      let run;
      if (cs && cs.dispatchRunCached) run = await cs.dispatchRunCached(id);
      else {
        const r = await f(`/api/sprints/dispatch/${encodeURIComponent(id)}`);
        if (!r.ok) return;
        run = await r.json();
      }
      if (!run) return;
      _planRuns.set(id, run);
      if (m.isConnected !== false) m.innerHTML = planRunTicketsHtml(run);
    } catch (_) { /* keep cached paint */ }
  }));
}

export async function retryTicket(issue, f = globalThis.fetch) {
  const run = _s.run;
  if (!run || (_s.retry[issue] && _s.retry[issue].pending)) return;
  _s.retry[issue] = { pending: true };
  _paint();
  try {
    const r = await f(`/api/sprints/${encodeURIComponent(run.sprint_label)}/retry-child`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ project: run.repo, tickets: [Number(issue)] }),
    });
    if (!r.ok) {
      let msg = `HTTP ${r.status}`;
      try {
        const j = await r.json();
        if (j && j.detail) msg = typeof j.detail === "string" ? j.detail : (j.detail.error || msg);
      } catch (_) { /* keep */ }
      throw new Error(msg);
    }
    delete _s.retry[issue];
  } catch (e) {
    _s.retry[issue] = { pending: false, error: `Could not retry: ${e.message}` };
  }
  _paint();
}

export function setFilter(key) {
  _s.filter = FILTERS.includes(key) ? key : "all";
  _paint();
}

export function toggleGroup(key) {
  _s.expanded[key] = !_s.expanded[key];
  _paint();
}

export function runTicketsInit(doc = globalThis.document) {
  if (!doc || doc.__runTicketsInit) return;
  doc.__runTicketsInit = true;
  onRepairsChange(() => _paint());
  const cs = globalThis.commanderStatus;
  if (cs && cs.onError) cs.onError(() => _paint());
  doc.addEventListener("click", (e) => {
    const fl = e.target.closest && e.target.closest('[data-ref="run.tickets"] .run-tk-filter');
    if (fl) return setFilter(fl.dataset.filter);
    const ex = e.target.closest && e.target.closest('[data-ref="run.tickets"] .run-tk-expand');
    if (ex) return toggleGroup(ex.dataset.group);
    const b = e.target.closest && e.target.closest('[data-ref="run.tickets"] .run-tk-retry');
    if (b && !b.disabled) retryTicket(b.dataset.issue);
  });
  _paint();
}
