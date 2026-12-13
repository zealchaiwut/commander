/* Plan view backlog panel (issue #2499).
 *
 * Searchable, filterable list of backlog tickets (not in any sprint) whose rows
 * can be dragged onto a draft sprint. Drops use the existing endpoints:
 *   POST /api/sprint-planning/assign          (add ticket to the sprint)
 *   POST /api/sprints/{label}/tickets/reorder (persist position)
 * Selector: plan.backlog-panel. Desktop only, vanilla JS.
 */

import { planPatchHtml } from "./plan-refresh.js";

const _esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

export const PLAN_BACKLOG_FILTERS = ["all", "ready", "needs-ac", "sit"];
/** The single merged chip set: the original four plus size and unestimated (#2844). */
export const PLAN_BACKLOG_CHIPS = [...PLAN_BACKLOG_FILTERS, "S", "M", "L", "XL", "unestimated"];
const FILTER_TEXT = {
  all: "All", ready: "Ready", "needs-ac": "Needs AC", sit: "SIT",
  S: "S", M: "M", L: "L", XL: "XL", unestimated: "Unestimated",
};

export const PLAN_BACKLOG_ROWS = 15;

const _milestone = (t) => (t && t.milestone && t.milestone.title) || "";

const _labelNames = (t) =>
  (t.labels || []).map((l) => (typeof l === "string" ? l : (l && l.name) || ""));

/** True when the ticket body has an Acceptance Criteria heading. */
export function planTicketHasAc(t) {
  const body = ((t && t.body) || "").trim();
  return /^#{1,6}\s+(acceptance\s+criteria|acceptance)\b/im.test(body);
}

export function planTicketIsSit(t) {
  return _labelNames(t).some((n) => n.toLowerCase() === "sit");
}

/** size-S/M/L/XL label -> "S"/"M"/"L"/"XL", else null. */
export function planTicketSize(t) {
  for (const n of _labelNames(t)) {
    const m = /^size-(S|M|L|XL)$/i.exec(n);
    if (m) return m[1].toUpperCase();
  }
  return null;
}

/** Search (title / number, case-insensitive) combined with exactly one chip filter. */
export function planFilterTickets(tickets, search, filter, milestone = "") {
  const q = String(search || "").trim().toLowerCase().replace(/^#/, "");
  return (tickets || []).filter((t) => {
    if (q && !(String(t.title || "").toLowerCase().includes(q) || String(t.number).includes(q))) {
      return false;
    }
    if (milestone && _milestone(t) !== milestone) return false;
    if (["S", "M", "L", "XL"].includes(filter)) return planTicketSize(t) === filter;
    if (filter === "unestimated") return !planTicketSize(t);
    if (filter === "ready") return planTicketHasAc(t);
    if (filter === "needs-ac") return !planTicketHasAc(t);
    if (filter === "sit") return planTicketIsSit(t);
    return true;
  });
}

export function planBacklogRowHtml(t) {
  const size = planTicketSize(t);
  const ac = planTicketHasAc(t)
    ? '<span class="plan-chip plan-chip--ok" data-chip="ac" data-ac="present">AC ✓</span>'
    : '<span class="plan-chip plan-chip--warn" data-chip="ac" data-ac="missing">no AC</span>';
  const sz = size
    ? `<span class="plan-chip plan-chip--size" data-chip="size" data-size="${size}">${size}</span>`
    : '<span class="plan-chip plan-chip--none" data-chip="size" data-size="">unsized</span>';
  return `<div class="plan-bl-row" draggable="true" data-issue="${_esc(t.number)}">` +
    `<span class="plan-bl-handle" data-ref-role="drag-handle" aria-hidden="true">⋮⋮</span>` +
    `<div class="plan-bl-main"><div><span class="mono plan-ticket-num">#${_esc(t.number)}</span> ` +
    `<span class="plan-bl-title">${_esc(t.title)}</span></div>` +
    `<div class="plan-bl-chips">${ac}${sz}</div></div></div>`;
}

export function planBacklogListHtml(tickets, search, filter, milestone = "") {
  const shown = planFilterTickets(tickets, search, filter, milestone);
  if (!shown.length) {
    const msg = (tickets || []).length ? "No tickets match your search." : "No backlog tickets.";
    return `<div class="plan-bl-empty" data-ref-role="empty">${msg}</div>`;
  }
  return shown.map(planBacklogRowHtml).join("");
}

export function planBacklogPanelHtml(state) {
  const chips = PLAN_BACKLOG_CHIPS.map((f) =>
    `<button type="button" class="plan-bl-chip${state.filter === f ? " is-active" : ""}" ` +
    `data-filter="${f}" aria-pressed="${state.filter === f}">${FILTER_TEXT[f]}</button>`).join("");
  const mss = [...new Set(state.tickets.map(_milestone).filter(Boolean))];
  const msSel = mss.length
    ? `<select class="plan-bl-ms" aria-label="Filter by milestone"><option value="">All milestones</option>` +
      mss.map((m) => `<option value="${_esc(m)}"${state.milestone === m ? " selected" : ""}>${_esc(m)}</option>`).join("") +
      `</select>` : "";
  const item = (act, text) =>
    `<button type="button" role="menuitem" class="plan-row-menu-item" data-bl-action="${act}">${text}</button>`;
  return `<aside class="plan-bl-panel" data-ref="plan.backlog-panel">` +
    `<div class="plan-bl-head"><b>Backlog</b><span class="plan-chip plan-chip--none" data-role="count">${state.tickets.length}</span>` +
    `<a href="#" class="plan-bl-suggest" data-bl-action="suggest">Suggest fill</a>` +
    `<span class="plan-row-spacer"></span>` +
    `<button type="button" class="plan-row-btn plan-row-more" aria-haspopup="menu" aria-expanded="false" ` +
    `aria-label="Backlog actions" data-bl-menu-trigger>⋯</button>` +
    `<div class="plan-row-menu plan-bl-menu" role="menu" hidden>${item("estimate", "Estimate unsized")}${item("cleanup", "Clean up backlog")}</div></div>` +
    `<div class="plan-bl-controls"><input type="search" class="plan-bl-search" placeholder="Search backlog…" ` +
    `aria-label="Search backlog" value="${_esc(state.search)}">` +
    `<div class="plan-bl-chips-row" role="group" aria-label="Backlog filter">${chips}</div>${msSel}</div>` +
    `<div class="plan-bl-error" role="alert" data-role="error" hidden></div>` +
    `<div class="plan-bl-list" data-role="list">${planBacklogListHtml(state.tickets, state.search, state.filter, state.milestone)}</div>` +
    `<div class="plan-bl-foot"><a href="https://github.com/${_esc(state.repo || "")}/issues" target="_blank" rel="noopener" data-role="view-all">` +
    `View all ${state.tickets.length} in Issues</a></div>` +
    `<div class="plan-bl-drop-hint">Drop tickets here or create a new draft sprint</div>` +
    `</aside>`;
}

/**
 * Where a drop lands. Returns { label, index } for a draft sprint unit, or null
 * when the unit is not a draft sprint (running / settled) so the drop is rejected.
 * `unit` is a DOM-like element; `y` is the pointer's clientY.
 */
export function planDropTarget(unit, y) {
  if (!unit) return null;
  const isDraft = unit.querySelector(
    '[data-ref="plan.sprint-row-ready"], [data-ref="plan.sprint-not-ready"]');
  if (!isDraft) return null;
  const card = unit.querySelector("[data-label]");
  const label = card && card.dataset.label;
  if (!label) return null;
  const rows = Array.from(unit.querySelectorAll(".plan-ticket-row[data-issue]"));
  let index = rows.length;
  for (let i = 0; i < rows.length; i++) {
    const r = rows[i].getBoundingClientRect();
    if (y < r.top + r.height / 2) { index = i; break; }
  }
  return { label, index, existing: rows.map((r) => Number(r.dataset.issue)) };
}

/** The single "+ New sprint" drop target shown in place of empty drafts (#2858). */
export function planNewSprintTargetHtml() {
  return `<div class="smgmt-sprint-unit plan-new-sprint" data-ref="plan.new-sprint" ` +
    `role="button" tabindex="0">+ New sprint<span class="plan-new-sprint-hint"> — drop a ticket here</span></div>`;
}

/** Next free sprint-N label given every known label (dotted children count by base). */
export function planNextSprintLabel(labels) {
  let max = 0;
  for (const l of labels || []) {
    const m = /^sprint-(\d+)/.exec(String(l));
    if (m) max = Math.max(max, Number(m[1]));
  }
  return `sprint-${max + 1}`;
}

/** Drop a backlog ticket on + New sprint: assigning a fresh label creates the sprint. */
export async function planDropNewSprint({ issue, labels, fetch: f = globalThis.fetch }) {
  const label = planNextSprintLabel(labels);
  try {
    await _post(f, "/api/sprint-planning/assign", { issue, sprint_label: label });
  } catch (e) {
    return { ok: false, error: `Could not create ${label}: ${e.message}` };
  }
  return { ok: true, label };
}

async function _post(f, url, body) {
  const res = await f(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = "";
    try { detail = (await res.json()).detail || ""; } catch (_) { /* ignore */ }
    throw new Error(detail || `HTTP ${res.status}`);
  }
}

/**
 * Add `issue` to the draft sprint and persist its position. Resolves
 * { ok:true } or { ok:false, error }. On failure after a successful add the
 * assignment is rolled back so the persisted state matches the UI.
 */
export async function planDropTicket({ issue, label, index, existing, repo, fetch: f = globalThis.fetch }) {
  try {
    await _post(f, "/api/sprint-planning/assign", { issue, sprint_label: label });
  } catch (e) {
    return { ok: false, error: `Could not add #${issue} to ${label}: ${e.message}` };
  }
  const base = (existing || []).filter((n) => n !== issue);
  if (index < base.length) {
    const order = [...base.slice(0, index), issue, ...base.slice(index)];
    try {
      await _post(f, `/api/sprints/${encodeURIComponent(label)}/tickets/reorder`,
        { issue_numbers: order, project: repo });
    } catch (e) {
      try { await _post(f, "/api/sprint-planning/assign", { issue, sprint: null }); } catch (_) { /* best effort */ }
      return { ok: false, error: `Could not reorder #${issue} in ${label}: ${e.message}` };
    }
  }
  return { ok: true };
}

const _state = { tickets: [], search: "", filter: "all", milestone: "", repo: "" };

function _mount() {
  return typeof document !== "undefined" ? document.getElementById("plan-backlog-mount") : null;
}

function _refreshList() {
  const m = _mount();
  if (!m) return;
  const list = m.querySelector('[data-role="list"]');
  if (list) planPatchHtml(list, planBacklogListHtml(_state.tickets, _state.search, _state.filter, _state.milestone));
  const count = m.querySelector('[data-role="count"]');
  if (count) count.textContent = String(_state.tickets.length);
  const all = m.querySelector('[data-role="view-all"]');
  if (all) all.textContent = `View all ${_state.tickets.length} in Issues`;
  m.querySelectorAll("[data-filter]").forEach((b) => {
    const on = b.dataset.filter === _state.filter;
    b.classList.toggle("is-active", on);
    b.setAttribute("aria-pressed", String(on));
  });
}

function _showError(msg) {
  const m = _mount();
  const el = m && m.querySelector('[data-role="error"]');
  if (!el) return;
  el.textContent = msg || "";
  el.hidden = !msg;
}

/** Called by the board renderer with the unassigned (backlog) tickets. */
export function planBacklogRender(tickets) {
  _state.tickets = tickets || [];
  const g = globalThis;
  _state.repo = typeof g._smgmtRepo === "function" ? g._smgmtRepo() || "" : "";
  const m = _mount();
  if (!m) return;
  if (!m.querySelector('[data-ref="plan.backlog-panel"]')) {
    m.innerHTML = planBacklogPanelHtml(_state);
  } else {
    _refreshList();
  }
}

async function _handleNewSprintDrop(issue) {
  const g = globalThis;
  const res = await planDropNewSprint({ issue, labels: g._smgmtKnownSprintLabels || [] });
  if (!res.ok) { _showError(res.error); return; }
  _showError("");
  _state.tickets = _state.tickets.filter((t) => t.number !== issue);
  _refreshList();
  if (typeof g.loadSprintMgmt === "function") g.loadSprintMgmt(true);
}

async function _handleDrop(issue, unit, y) {
  const g = globalThis;
  const target = planDropTarget(unit, y);
  if (!target) return; // non-draft sprint: reject, no change
  const repo = typeof g._smgmtRepo === "function" ? g._smgmtRepo() : "";
  const res = await planDropTicket({ issue, ...target, repo });
  if (!res.ok) { _showError(res.error); return; }
  _showError("");
  _state.tickets = _state.tickets.filter((t) => t.number !== issue);
  _refreshList();
  if (typeof g.loadSprintMgmt === "function") g.loadSprintMgmt(true);
}

async function _estimateUnsized() {
  const g = globalThis;
  const repo = typeof g._smgmtRepo === "function" ? g._smgmtRepo() : "";
  const toast = typeof g._smgmtShowToast === "function" ? g._smgmtShowToast : () => {};
  const todo = _state.tickets.filter((t) => !planTicketSize(t));
  if (!repo) { toast("No repo configured — cannot estimate"); return; }
  if (!todo.length) { toast("No unsized backlog tickets"); return; }
  let ok = 0;
  for (const t of todo) {
    try {
      const r = await g.fetch(`/api/issues/${t.number}/estimate?repo=${encodeURIComponent(repo)}`, { method: "POST" });
      if (r.ok) ok++;
    } catch (_) { /* counted as failed */ }
  }
  toast(`Estimated ${ok} of ${todo.length} ticket${todo.length === 1 ? "" : "s"}`);
  if (ok && typeof g.loadSprintMgmt === "function") g.loadSprintMgmt(true);
}

function _closeBlMenu(doc) {
  doc.querySelectorAll(".plan-bl-menu").forEach((m) => { m.hidden = true; });
  doc.querySelectorAll("[data-bl-menu-trigger]").forEach((b) => b.setAttribute("aria-expanded", "false"));
}

/** Install delegated handlers once. */
export function planBacklogInit(doc = globalThis.document) {
  if (!doc || doc.__planBacklogInit) return;
  doc.__planBacklogInit = true;
  doc.addEventListener("input", (e) => {
    if (!(e.target.closest && e.target.closest(".plan-bl-search"))) return;
    _state.search = e.target.value;
    _refreshList();
  });
  doc.addEventListener("change", (e) => {
    if (!(e.target.closest && e.target.closest(".plan-bl-ms"))) return;
    _state.milestone = e.target.value;
    _refreshList();
  });
  doc.addEventListener("click", (e) => {
    const g = globalThis;
    const trig = e.target.closest && e.target.closest("[data-bl-menu-trigger]");
    if (trig) {
      const menu = trig.parentElement.querySelector(".plan-bl-menu");
      const open = menu.hidden;
      _closeBlMenu(doc);
      menu.hidden = !open;
      trig.setAttribute("aria-expanded", String(open));
      return;
    }
    const act = e.target.closest && e.target.closest("[data-bl-action]");
    if (act) {
      e.preventDefault();
      _closeBlMenu(doc);
      const a = act.dataset.blAction;
      if (a === "estimate") _estimateUnsized();
      else if (a === "cleanup" && typeof g._blCleanupBacklog === "function") g._blCleanupBacklog(null);
      else if (a === "suggest" && typeof g.smgmtPlanNextSprint === "function") g.smgmtPlanNextSprint();
      return;
    }
    if (!(e.target.closest && e.target.closest(".plan-bl-menu"))) _closeBlMenu(doc);
    const b = e.target.closest && e.target.closest(".plan-bl-chip[data-filter]");
    if (!b) return;
    _state.filter = b.dataset.filter;
    _refreshList();
  });
  doc.addEventListener("dragstart", (e) => {
    const row = e.target.closest && e.target.closest(".plan-bl-row");
    if (!row) return;
    e.dataTransfer.setData("text/plain", row.dataset.issue);
    e.dataTransfer.setData("application/x-plan-backlog-issue", row.dataset.issue);
    e.dataTransfer.effectAllowed = "move";
  });
  doc.addEventListener("dragover", (e) => {
    if (e.target.closest && e.target.closest(".plan-new-sprint")) { e.preventDefault(); return; }
    const unit = e.target.closest && e.target.closest(".smgmt-sprint-unit");
    if (unit && planDropTarget(unit, e.clientY)) e.preventDefault();
  });
  doc.addEventListener("drop", (e) => {
    const unit = e.target.closest && e.target.closest(".smgmt-sprint-unit");
    if (!unit) return;
    const raw = e.dataTransfer.getData("application/x-plan-backlog-issue");
    if (!raw) return;
    e.preventDefault();
    if (unit.classList && unit.classList.contains("plan-new-sprint")) { _handleNewSprintDrop(Number(raw)); return; }
    _handleDrop(Number(raw), unit, e.clientY);
  });
}
