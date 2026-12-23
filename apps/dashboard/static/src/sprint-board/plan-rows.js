/* Plan view collapsed sprint rows (issue #2497).
 *
 * One collapsed row per sprint with exactly one state-based primary action
 * (running -> View run, ready -> Run). Every other action lives in the ⋯ menu.
 * Selectors follow the design contract: plan.sprint-row-running,
 * plan.sprint-row-ready, plan.sprint-actions-menu.
 */

import { snapshotProgress } from "../shared/sprint-progress.js";
import { planToggleExpanded } from "../run/run-tickets.js";
import { planDraftAgeFor } from "./plan-readiness.js";

const _esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

/** State -> the single primary action. Exported for tests. */
export function planPrimaryActionFor(state) {
  if (state === "running") return "view-run";
  if (state === "ready") return "run";
  return null;
}

/** Delete draft is only available for draft sprints. */
export function planCanDeleteDraft(planState) {
  return ["", "draft", "planned", "planning"].includes(
    String(planState || "").toLowerCase(),
  );
}

/** Existing dispatch/overnight command strings for a sprint label. */
export function planCommandFor(kind, label, repo, origin) {
  const path = kind === "overnight" ? "overnight" : "dispatch";
  const body = JSON.stringify({ all: true, repo: repo || "" });
  return (
    `curl -X POST ${origin || ""}/api/sprints/${encodeURIComponent(label)}/${path}` +
    ` -H 'Content-Type: application/json' -d '${body}'`
  );
}

/** done/total for a running sprint, straight from the live API snapshot. */
export function planProgress(live, fallbackTotal) {
  if (!live) return { done: 0, total: fallbackTotal || 0 };
  const legacy =
    (live.done_count || 0) + (live.failed_count || 0) + (live.skipped_count || 0);
  return snapshotProgress(live, { done: legacy, total: live.total_count || fallbackTotal || 0 });
}

/** ⋯ trigger + actions menu. Delete is only enabled for an empty sprint. */
export function planMenuHtml(label, display, canDelete, ticketCount = 0) {
  const l = _esc(label);
  const hasTickets = ticketCount > 0;
  const delOk = canDelete && !hasTickets;
  const delDisabled = delOk ? "" : ` disabled aria-disabled="true" title="${hasTickets ? "Move the tickets to backlog first" : "Only draft sprints can be deleted"}"`;
  const moveDisabled = hasTickets ? "" : ' disabled aria-disabled="true" title="No tickets to move"';
  const item = (act, text, extra = "", cls = "") =>
    `<button type="button" role="menuitem" class="plan-row-menu-item${cls}" data-menu-action="${act}" data-label="${l}"${extra}>${text}</button>`;
  return `<button type="button" class="plan-row-btn plan-row-more" aria-haspopup="menu" aria-expanded="false"
      aria-label="${_esc(display)} actions" data-menu-trigger="${l}">⋯</button>
    <div class="plan-row-menu" data-ref="plan.sprint-actions-menu" role="menu" hidden>
      ${item("edit", "Edit sprint")}
      ${item("move-to-backlog", ticketCount === 1 ? "Move ticket to backlog" : "Move tickets to backlog", moveDisabled)}
      ${item("preflight", "Preflight")}
      ${item("reconcile", "Reconcile")}
      ${item("copy-dispatch", "Copy dispatch command")}
      ${item("copy-overnight", "Copy overnight command")}
      ${item("delete", "Delete empty sprint", delDisabled, " plan-row-menu-item--danger")}
    </div>`;
}

/**
 * Row HTML. opts: { state: 'running'|'ready', display, ticketCount, live,
 * canDelete }. `label` is the raw sprint label.
 */
export function planSprintRowHtml(label, opts) {
  const { state, display, ticketCount, live, canDelete } = opts;
  const l = _esc(label);
  const action = planPrimaryActionFor(state);
  const pct = (n, t) => (t > 0 ? Math.round((n / t) * 100) : 0);
  let chip, primary, progress = "";
  if (state === "running") {
    const { done, total } = planProgress(live, ticketCount);
    chip = '<span class="plan-row-chip plan-row-chip--running">Running</span>';
    progress =
      `<div class="plan-row-bar" aria-hidden="true"><div style="width:${pct(done, total)}%"></div></div>` +
      `<span class="plan-row-count mono" data-ref="plan.sprint-row.progress">${done}/${total}</span>`;
    primary = `<button type="button" class="plan-row-btn" data-action="${action}"
      onclick="event.stopPropagation();_smgmtShowSubView('running')">View run</button>`;
  } else {
    chip = '<span class="plan-row-chip plan-row-chip--ready">Ready</span>';
    primary = `<button type="button" class="plan-row-btn plan-row-btn--pri" data-action="${action}"
      onclick="event.stopPropagation();smgmtRunSprint('${l}')">▶ Run</button>`;
  }
  const runId = (state === "running" && live && live.dispatch && live.dispatch.run_id) || "";
  const open = !!opts.expanded;
  const tickets = state === "running"
    ? `<div class="plan-row-tickets" id="plan-tickets-${l}" data-ref="plan.running-tickets" data-label="${l}" data-run-id="${_esc(runId)}"${open ? "" : " hidden"}></div>`
    : "";
  return `<div class="plan-row-wrap">${_rowInner(label, display, ticketCount, state, chip, progress, primary, canDelete, open)}${tickets}</div>`;
}

function _rowInner(label, display, ticketCount, state, chip, progress, primary, canDelete, open) {
  const l = _esc(label);
  const toggle = state === "running"
    ? `<button type="button" class="plan-row-btn plan-row-expand" data-expand-toggle="${l}" data-ref="plan.sprint-row.expander" aria-expanded="${open ? "true" : "false"}" aria-controls="plan-tickets-${l}" aria-label="${_esc(display)} tickets">▾</button>`
    : "";
  return `<div class="plan-row smgmt-sprint-unit-row" id="smgmt-card-${l}" data-label="${l}"
      data-ref="plan.sprint-row-${state}">
    ${toggle}${chip}<b class="plan-row-name smgmt-sprint-name">${_esc(display)}</b>
    <span class="plan-row-meta">${ticketCount} ticket${ticketCount === 1 ? "" : "s"}${state === "running" ? "" : (planDraftAgeFor(label) ? ` · ${_esc(planDraftAgeFor(label))}` : "")}</span>
    <span class="plan-row-spacer"></span>${progress}${primary}
    ${planMenuHtml(label, display, canDelete, ticketCount)}
  </div>`;
}

let _openMenu = null;

export function planCloseMenu(restoreFocus = true) {
  if (!_openMenu) return;
  const { menu, trigger } = _openMenu;
  menu.hidden = true;
  trigger.setAttribute("aria-expanded", "false");
  _openMenu = null;
  if (restoreFocus) trigger.focus();
}

export function planOpenMenu(trigger) {
  const menu = trigger.parentElement.querySelector('[data-ref="plan.sprint-actions-menu"]');
  if (!menu) return;
  planCloseMenu(false);
  menu.hidden = false;
  trigger.setAttribute("aria-expanded", "true");
  _openMenu = { menu, trigger };
  const first = menu.querySelector("button:not([disabled])");
  if (first) first.focus();
}

async function _copy(text) {
  const fn = globalThis._copyTextWithFallback;
  if (typeof fn === "function") return fn(text);
  return navigator.clipboard.writeText(text);
}

async function _runMenuAction(act, label) {
  const g = globalThis;
  if (act === "preflight") return g.smgmtOpenPreflightWarnings(label);
  if (act === "reconcile") return g.smgmtReconcileSprint(label);
  if (act === "delete") return g.smgmtDeleteSprint(label);
  if (act === "edit") return g.smgmtStartRename(label, { stopPropagation() {} });
  if (act === "move-to-backlog") return g.smgmtMoveSprintTicketsToBacklog(label);
  const repo = typeof g._smgmtRepo === "function" ? g._smgmtRepo() : "";
  const text = planCommandFor(
    act === "copy-overnight" ? "overnight" : "dispatch",
    label, repo, g.location ? g.location.origin : "",
  );
  try {
    await _copy(text);
    if (typeof g._smgmtShowToast === "function") g._smgmtShowToast("Command copied");
  } catch (_) {
    if (typeof g._smgmtShowToast === "function") g._smgmtShowToast("Copy failed");
  }
}

/** Install document-level handlers once (click, Escape, outside-click). */
export function planRowsInit(doc = globalThis.document) {
  if (!doc || doc.__planRowsInit) return;
  doc.__planRowsInit = true;
  doc.addEventListener("click", (e) => {
    const exp = e.target.closest && e.target.closest("[data-expand-toggle]");
    if (exp) {
      e.stopPropagation();
      planToggleExpanded(exp.dataset.expandToggle, doc);
      return;
    }
    const trig = e.target.closest && e.target.closest("[data-menu-trigger]");
    if (trig) {
      e.stopPropagation();
      if (_openMenu && _openMenu.trigger === trig) planCloseMenu();
      else planOpenMenu(trig);
      return;
    }
    const item = e.target.closest && e.target.closest("[data-menu-action]");
    if (item && !item.disabled) {
      const act = item.dataset.menuAction, label = item.dataset.label;
      planCloseMenu();
      _runMenuAction(act, label);
      return;
    }
    if (_openMenu && !_openMenu.menu.contains(e.target)) planCloseMenu(false);
  });
  doc.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && _openMenu) {
      e.preventDefault();
      planCloseMenu();
    }
  });
}
