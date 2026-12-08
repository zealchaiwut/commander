/* Run view ticket list (issue #2501). Selector: run.tickets.
 *
 * Pure derivation/render helpers plus a small DOM driver. Data comes from
 * GET /api/sprints/dispatch/{run_id} (same snapshot as the run header);
 * Retry posts to /api/sprints/{label}/retry-child. Desktop, light theme.
 */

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
  const text = String((o && o.detail) || run.error || "").trim();
  if (!text) return "Step failed";
  const first = text.split("\n").map((l) => l.trim()).filter(Boolean)[0] || text;
  return first.length > 200 ? `${first.slice(0, 197)}…` : first;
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
      issue: t.issue, title: titles[String(t.issue)] || "", status: t.status, steps,
      failed: t.status === "failed", current: false, currentStep: null,
      startedAt: null, reason: "", failedStep: null,
    };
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
      row.failedStep = run.failed_step ||
        ((steps.find((x) => x.state === "failed") || {}).name) || "coder";
      const s = steps.find((x) => x.name === row.failedStep);
      if (s) s.state = "failed";
    }
    return row;
  });
}

const CHIP = {
  ok: "background:#DCFCE7;color:#166534", failed: "background:#FEE2E2;color:#991B1B",
  running: "background:#DBEAFE;color:#1E40AF", pending: "background:#F4F4F5;color:#71717A",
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

export function rowHtml(r, opts = {}) {
  const { logUrl = "#", retry = {}, nowMs = Date.now() } = opts;
  const icon = r.failed ? "✕" : r.status === "done" ? "✓" : r.status === "skipped" ? "–"
    : r.current ? "●" : "○";
  const iconColor = r.failed ? "#B91C1C" : r.status === "done" ? "#16A34A" : r.current ? "#2563EB" : "#A1A1AA";
  const attrs = (r.failed ? ' data-ref="run.failure-row"' : r.current ? ' data-ref="run.current-row"' : "") +
    ` data-issue="${_esc(r.issue)}" data-status="${_esc(r.status)}"`;
  const style = r.failed ? "background:#FEF2F2" : r.current ? "background:#EFF6FF;box-shadow:inset 3px 0 0 #2563EB" : "";
  const chips = r.steps.map((s) => _chip(s, r.startedAt, nowMs)).join("");
  const title = `<span class="run-tk-title" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis${r.current ? ";font-weight:600" : ""}">${_esc(r.title || `Ticket #${r.issue}`)}</span>`;
  let body;
  if (r.failed) {
    body = `<div style="flex:1;min-width:0">${title}` +
      `<div class="run-tk-reason" style="font-size:12px;color:#991B1B;margin-top:2px">${_esc(r.reason)}</div>` +
      (retry.error ? `<div class="run-tk-error" role="alert" style="font-size:12px;color:#991B1B;margin-top:2px">${_esc(retry.error)}</div>` : "") +
      `</div>${chips}` +
      `<a class="btn sm run-tk-log" href="${_esc(logUrl)}">Log</a>` +
      `<button class="btn sm pri run-tk-retry" type="button" data-action="retry" data-issue="${_esc(r.issue)}"` +
      `${retry.pending ? " disabled" : ""}>${retry.pending ? "Retrying…" : "Retry"}</button>`;
  } else {
    body = `<div style="flex:1;min-width:0">${title}</div>${chips}`;
  }
  return `<div class="row run-tk-row"${attrs} style="display:flex;align-items:center;gap:10px;padding:8px 16px;${style}">` +
    `<span style="color:${iconColor};font-weight:700">${icon}</span>` +
    `<span class="mono" style="color:#71717A">#${_esc(r.issue)}</span>${body}</div>`;
}

export function runTicketsHtml(run, opts = {}) {
  const rows = deriveRows(run);
  const child = childSprintLabel(run && run.sprint_label);
  const retryState = opts.retry || {};
  const list = rows.length
    ? rows.map((r) => rowHtml(r, {
        retry: retryState[r.issue] || {}, nowMs: opts.nowMs,
        logUrl: opts.logUrl ? opts.logUrl(r.issue) : "#",
      })).join("")
    : `<div class="row" style="padding:12px 16px;color:#71717A">No tickets</div>`;
  const note = child
    ? `Retry collects failed tickets into <b style="color:#18181B">${_esc(child)}</b>. It runs after this sprint finishes, or right away if nothing else is running.`
    : "Retry collects failed tickets into a child sprint.";
  return `<section class="card" data-ref="run.tickets" style="margin-bottom:12px;background:#fff;border:1px solid #E4E4E7;border-radius:10px">` +
    `<div style="display:flex;align-items:center;gap:8px;padding:12px 16px"><b>Tickets</b>` +
    `<span style="color:#71717A;font-size:12px">in run order</span></div>${list}` +
    `<div data-ref="run.child-retry-note" style="padding:10px 16px;border-top:1px solid #F0F0F2;background:#FAFAFA;border-radius:0 0 10px 10px;color:#52525B;font-size:12px">${note}</div>` +
    `</section>`;
}

// ── DOM driver ───────────────────────────────────────────────────────────────
const _s = { run: null, retry: {}, timer: null };

function _mount() {
  return typeof document !== "undefined" ? document.getElementById("run-tickets-mount") : null;
}

function _paint() {
  const m = _mount();
  if (m) m.innerHTML = runTicketsHtml(_s.run, {
    retry: _s.retry,
    logUrl: (n) => `/run_browser.html?issue=${encodeURIComponent(n)}`,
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
  if (!runId) { _s.run = null; _paint(); return; }
  try {
    const r = await f(`/api/sprints/dispatch/${encodeURIComponent(runId)}`);
    if (r.ok) _s.run = await r.json();
  } catch (_) { /* keep last good state */ }
  _paint();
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

export function runTicketsInit(doc = globalThis.document) {
  if (!doc || doc.__runTicketsInit) return;
  doc.__runTicketsInit = true;
  doc.addEventListener("click", (e) => {
    const b = e.target.closest && e.target.closest('[data-ref="run.tickets"] .run-tk-retry');
    if (b && !b.disabled) retryTicket(b.dataset.issue);
  });
  _paint();
}
