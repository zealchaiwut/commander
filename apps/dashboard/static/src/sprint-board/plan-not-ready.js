/* Plan view not-ready sprint block (issue #2498).
 *
 * A draft sprint whose GET /api/sprints/{label}/preflight reports it as not
 * ready renders expanded: primary "Fix readiness", disabled Run, a 2x2
 * readiness checklist and one row per ticket. Every value comes from the
 * preflight response. Selectors: plan.sprint-not-ready, plan.readiness-checklist.
 */

import { planMenuHtml } from "./plan-rows.js";
import { planPatchHtml } from "./plan-refresh.js";
import { planSetReadiness, planEstimateText, planSizeChipText, planDraftAgeFor } from "./plan-readiness.js";

export const PLAN_COLLAPSED_ROWS = 5;

const _esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const DEFAULT_MINUTES = { S: 5, M: 15, L: 30, XL: 60 };

function _fmtMin(m) {
  if (m >= 60) {
    const h = m / 60;
    return `${Number.isInteger(h) ? h : Math.round(h * 10) / 10}h`;
  }
  return `${m}m`;
}

/**
 * Four checklist items from a preflight payload, fixed order:
 * missing AC, unestimated, branch collisions, budget.
 * opts: { budgetMinutes, sizeMinutes(letter) }.
 * Collisions = an unresolvable dependency cycle between tickets' touched files.
 */
export function planReadinessItems(pf, opts = {}) {
  const srv = pf && pf.sprint_readiness;
  if (srv && Array.isArray(srv.checks)) {
    return srv.checks.map((c) => ({
      key: c.key, ok: c.ok, count: c.count, text: c.text, action: c.action || null,
    }));
  }
  const w = (pf && pf.warnings) || {};
  const missingAc = (w.missing_ac || []).length;
  const unest = (w.unestimated || []).length;
  const collisions = pf && Array.isArray(pf.cycle) && pf.cycle.length ? pf.cycle.length : 0;
  const sizeMin = opts.sizeMinutes || ((l) => DEFAULT_MINUTES[l] || 0);
  const cap = opts.budgetMinutes > 0 ? opts.budgetMinutes : 180;
  const tickets = (pf && pf.dag && pf.dag.tickets) || [];
  const total = tickets.reduce((a, t) => a + (t.size ? sizeMin(t.size) : 0), 0);
  const over = total > cap;
  const plural = (n, s) => `${n} ${s}${n === 1 ? "" : "s"}`;
  return [
    { key: "missing-ac", ok: missingAc === 0, count: missingAc,
      text: missingAc ? `${plural(missingAc, "ticket")} missing AC` : "All tickets have AC" },
    { key: "unestimated", ok: unest === 0, count: unest,
      text: unest ? `${plural(unest, "ticket")} not estimated` : "All tickets estimated" },
    { key: "collisions", ok: collisions === 0, count: collisions,
      text: collisions ? `${plural(collisions, "branch collision")}` : "No branch collisions" },
    { key: "budget", ok: !over, count: total,
      text: over
        ? `Over budget (${_fmtMin(total - cap)} over ${_fmtMin(cap)})`
        : `Fits budget (${_fmtMin(cap - total)} headroom)` },
  ];
}

/** Not ready = preflight says ok:false or any checklist item fails. */
export function planIsNotReady(pf, opts = {}) {
  if (!pf) return false;
  if (pf.ok === false) return true;
  if (pf.sprint_readiness) return !pf.sprint_readiness.ready;
  return planReadinessItems(pf, opts).some((i) => !i.ok);
}

/** One ticket row model per ticket in the preflight DAG payload. */
export function planTicketRows(pf) {
  const missing = new Set((pf && pf.warnings && pf.warnings.missing_ac) || []);
  return ((pf && pf.dag && pf.dag.tickets) || []).map((t) => ({
    number: t.number,
    title: t.title || "",
    hasAc: !missing.has(t.id),
    size: t.size || null,
    estimateStatus: t.estimate_status || "",
  }));
}

function _checklistHtml(items) {
  return `<div class="plan-checklist" data-ref="plan.readiness-checklist">` +
    items.map((i) =>
      `<div class="plan-check plan-check--${i.ok ? "pass" : "fail"}" data-check="${i.key}" data-status="${i.ok ? "pass" : "fail"}">` +
      `<span class="plan-check-icon" aria-hidden="true">${i.ok ? "✓" : "✕"}</span>` +
      `<span class="plan-check-text"><span class="plan-visually-hidden">${i.ok ? "Pass: " : "Fail: "}</span>${_esc(i.text)}</span>` +
      (!i.ok && i.action
        ? `<button type="button" class="plan-row-btn plan-check-action" data-check-action="${_esc(i.action.type)}" data-check="${_esc(i.key)}">${_esc(i.action.label)}</button>`
        : "") + `</div>`,
    ).join("") + `</div>`;
}

function _ticketRowHtml(t, sizeMinutes) {
  const ac = t.hasAc
    ? '<span class="plan-chip plan-chip--ok" data-chip="ac">AC ✓</span>'
    : '<span class="plan-chip plan-chip--warn" data-chip="ac">no AC</span>';
  const size = t.size
    ? `<span class="plan-chip plan-chip--size" data-chip="size" data-size="${_esc(t.size)}">${_esc(planSizeChipText(t.size, sizeMinutes) || t.size)}</span>`
    : `<span class="plan-chip plan-chip--none" data-chip="size" title="${_esc(t.estimateStatus || "No estimate yet; no retry queued")}">not estimated</span>`;
  return `<div class="plan-ticket-row" data-issue="${_esc(t.number)}"><span class="mono plan-ticket-num">#${_esc(t.number)}</span>` +
    `<span class="plan-ticket-title">${_esc(t.title)}</span>${ac}${size}</div>`;
}

/**
 * Block HTML. opts: { display, pf, busy, error, ready, budgetMinutes, sizeMinutes }.
 * When `ready` (fix succeeded and preflight is now clean) Run is enabled and
 * Fix readiness is no longer primary.
 */
export function planNotReadyHtml(label, opts) {
  const { display, pf, busy, error, budgetMinutes, sizeMinutes, expanded } = opts;
  const l = _esc(label);
  const items = planReadinessItems(pf, { budgetMinutes, sizeMinutes });
  const ready = !planIsNotReady(pf, { budgetMinutes, sizeMinutes });
  const rows = planTicketRows(pf);
  const hidden = expanded ? 0 : Math.max(0, rows.length - PLAN_COLLAPSED_ROWS);
  const shown = hidden ? rows.slice(0, PLAN_COLLAPSED_ROWS) : rows;
  const more = hidden
    ? `<button type="button" class="plan-row-btn plan-show-more" data-action="show-more" data-label="${l}">Show ${hidden} more</button>`
    : (expanded && rows.length > PLAN_COLLAPSED_ROWS
      ? `<button type="button" class="plan-row-btn plan-show-more" data-action="show-less" data-label="${l}">Show fewer</button>` : "");
  const chip = ready
    ? '<span class="plan-row-chip plan-row-chip--ready">Ready</span>'
    : '<span class="plan-row-chip plan-row-chip--warn">Not ready</span>';
  const fix = `<button type="button" class="plan-row-btn${ready ? "" : " plan-row-btn--pri"}" data-action="fix-readiness" data-label="${l}"${busy ? " disabled aria-disabled=\"true\"" : ""}>${busy ? "Fixing…" : "Fix readiness"}</button>`;
  const run = ready
    ? `<button type="button" class="plan-row-btn plan-row-btn--pri" data-action="run" data-label="${l}">▶ Run</button>`
    : `<button type="button" class="plan-row-btn" data-action="run" disabled aria-disabled="true">▶ Run</button>`;
  const waitMsg = busy && opts.waiting
    ? `<div class="plan-fix-waiting" role="status" data-ref-role="fix-waiting">${_esc(opts.waiting)}</div>` : "";
  const err = error
    ? `<div class="plan-fix-error" role="alert" data-ref-role="fix-error">${_esc(error)}</div>` : "";
  return `<div class="plan-not-ready${ready ? " plan-not-ready--ready" : ""}" id="smgmt-card-${l}" data-label="${l}" data-ref="plan.sprint-not-ready" data-expanded="true">
    <div class="plan-not-ready-head" style="position:relative">${chip}<b class="plan-row-name smgmt-sprint-name">${_esc(display)}</b>
      <span class="plan-row-meta">${rows.length} ticket${rows.length === 1 ? "" : "s"}${pf && pf.sprint_readiness ? ` · ${_esc(planEstimateText(pf.sprint_readiness))}` : ""}${planDraftAgeFor(label) ? ` · ${_esc(planDraftAgeFor(label))}` : ""}</span>
      <span class="plan-row-spacer"></span>${fix}${run}${planMenuHtml(label, display, true, rows.length)}</div>
    ${waitMsg}${err}${_checklistHtml(items)}
    <div class="plan-ticket-rows">${shown.map((t) => _ticketRowHtml(t, sizeMinutes)).join("")}</div>${more}
  </div>`;
}

import { preflightFor, preflightCacheClear } from "./preflight-cache.js";

async function _getPreflight(label, repo, fetchFn, fresh = false) {
  if (!fresh) return preflightFor(label, repo, fetchFn);
  preflightCacheClear();
  const r = await fetchFn(
    `/api/sprints/${encodeURIComponent(label)}/preflight?project=${encodeURIComponent(repo)}`);
  if (!r.ok) throw new Error(`preflight ${r.status}`);
  return r.json();
}

/**
 * Parse an SSE body into [{event, data}] frames (data JSON-decoded when it can be).
 */
export function planParseSse(text) {
  const out = [];
  for (const block of String(text || "").split(/\n\n+/)) {
    let event = "message";
    const data = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).trim());
    }
    if (!data.length) continue;
    let d = data.join("\n");
    try { d = JSON.parse(d); } catch (_) { /* keep raw */ }
    out.push({ event, data: d });
  }
  return out;
}

/** Error text from the final "done" event: one line per failed ticket, or "". */
export function planFixErrorsText(frames) {
  const done = frames.filter((fr) => fr.event === "done").pop();
  const errs = done && done.data && Array.isArray(done.data.errors) ? done.data.errors : [];
  return errs.length ? `Fix readiness hit ${errs.length} error(s): ${errs.join("; ")}` : "";
}

/** Last "Waiting for a free ICA slot" log line, or "". */
export function planFixWaitingText(frames) {
  const w = frames.filter((fr) => fr.event === "log" && /^Waiting for a free ICA slot/.test(String(fr.data)));
  return w.length ? String(w[w.length - 1].data) : "";
}

/**
 * Click handler body for Fix readiness. Sends exactly one preflight-fix POST
 * (an SSE stream, drained to completion), then re-fetches preflight.
 * `view` = { label, repo, state:{busy,error,pf}, render(), fetch }.
 */
export async function planFixReadiness(view) {
  const { label, repo, state } = view;
  const f = view.fetch || globalThis.fetch;
  if (state.busy) return;
  state.busy = true;
  state.error = null;
  view.render();
  try {
    const res = await f(
      `/api/sprints/${encodeURIComponent(label)}/preflight-fix?project=${encodeURIComponent(repo)}`,
      { method: "POST" });
    if (!res.ok) throw new Error(`Fix readiness failed (${res.status})`);
    let frames = [];
    if (res.body && res.body.getReader && typeof TextDecoder !== "undefined") {
      // Stream so a "Waiting for a free ICA slot" log shows while it waits.
      const reader = res.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        frames = planParseSse(buf);
        const w = planFixWaitingText(frames);
        if (w !== (state.waiting || "")) { state.waiting = w; view.render(); }
      }
    } else if (res.text) {
      frames = planParseSse(await res.text()); // drain the SSE stream to its end
    }
    state.waiting = "";
    state.error = planFixErrorsText(frames) || null;
    state.pf = await _getPreflight(label, repo, f, true);
  } catch (e) {
    state.error = e && e.message ? e.message : "Fix readiness failed";
  } finally {
    state.busy = false;
    view.render();
  }
}

const _states = new Map();

function _capOpts() {
  const g = globalThis;
  return {
    budgetMinutes: typeof g._smgmtBudgetMinutes === "function" ? g._smgmtBudgetMinutes() : 180,
    sizeMinutes: typeof g._sizeMinutes === "function" ? g._sizeMinutes : undefined,
  };
}

function _renderInto(label, display) {
  const st = _states.get(label);
  const unit = document.getElementById(`smgmt-unit-${label}`);
  if (!st || !unit) return;
  planPatchHtml(unit, planNotReadyHtml(label, { display, ...st, ..._capOpts() }));
}

/**
 * After the board renders, upgrade a draft sprint's collapsed row to the
 * expanded not-ready block when preflight reports it not ready.
 */
export async function planHydrateNotReady(label, display, repo, fetchFn = globalThis.fetch, onReadiness) {
  if (!label || !repo) return;
  try {
    const pf = await _getPreflight(label, repo, fetchFn);
    planSetReadiness(label, pf.sprint_readiness || null);
    if (typeof onReadiness === "function") onReadiness(label, pf.sprint_readiness || null);
    if (!planIsNotReady(pf, _capOpts())) {
      const meta = globalThis.document && document.querySelector(`#smgmt-card-${label} .plan-row-meta`);
      if (meta && pf.sprint_readiness && !meta.dataset.est) {
        meta.dataset.est = "1";
        meta.textContent += ` · ${planEstimateText(pf.sprint_readiness)}`;
      }
      return;
    }
    _states.set(label, { pf, busy: false, error: null });
    _renderInto(label, display);
  } catch (_) { /* leave the collapsed row */ }
}

/** Document-level click delegation, installed once. */
export function planNotReadyInit(doc = globalThis.document) {
  if (!doc || doc.__planNotReadyInit) return;
  doc.__planNotReadyInit = true;
  doc.addEventListener("click", (e) => {
    const btn = e.target.closest && e.target.closest('[data-action="fix-readiness"]');
    if (!btn || btn.disabled) return;
    const label = btn.dataset.label;
    const st = _states.get(label);
    if (!st) return;
    const g = globalThis;
    const repo = typeof g._smgmtRepo === "function" ? g._smgmtRepo() : "";
    const display = typeof g.sprintLabelDisplay === "function" ? g.sprintLabelDisplay(label) : label;
    planFixReadiness({ label, repo, state: st, render: () => _renderInto(label, display) });
  });
  doc.addEventListener("click", (e) => {
    const btn = e.target.closest && e.target.closest('[data-action="show-more"],[data-action="show-less"]');
    if (!btn) return;
    const label = btn.dataset.label;
    const st = _states.get(label);
    if (!st) return;
    st.expanded = btn.dataset.action === "show-more";
    const g = globalThis;
    _renderInto(label, typeof g.sprintLabelDisplay === "function" ? g.sprintLabelDisplay(label) : label);
  });
  doc.addEventListener("click", (e) => {
    const btn = e.target.closest && e.target.closest("[data-check-action]");
    if (!btn) return;
    const unit = btn.closest("[data-label]");
    const label = unit && unit.dataset.label;
    const g = globalThis;
    const type = btn.dataset.checkAction;
    if (type === "draft_ac" || type === "estimate") {
      // Both run the existing preflight-fix flow (drafts AC via BA, estimates unsized).
      const st = _states.get(label);
      const repo = typeof g._smgmtRepo === "function" ? g._smgmtRepo() : "";
      const display = typeof g.sprintLabelDisplay === "function" ? g.sprintLabelDisplay(label) : label;
      if (st) planFixReadiness({ label, repo, state: st, render: () => _renderInto(label, display) });
    } else if (typeof g.smgmtOpenPreflightWarnings === "function") {
      g.smgmtOpenPreflightWarnings(label);
    }
  });
  doc.addEventListener("click", (e) => {
    const btn = e.target.closest && e.target.closest('.plan-not-ready [data-action="run"]');
    if (!btn || btn.disabled) return;
    if (typeof globalThis.smgmtRunSprint === "function") globalThis.smgmtRunSprint(btn.dataset.label);
  });
}
