/* Plan view backlog panel (issues #2499, #3057).
 *
 * Read-only, searchable, filterable list of backlog tickets (not in any
 * sprint). Tickets are put into sprints via Bulk create, not from here.
 * Selector: plan.backlog-panel. Vanilla JS.
 */

import { planPatchHtml } from "./plan-refresh.js";

const _esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

export const PLAN_BACKLOG_FILTERS = ["all", "ready", "needs-ac", "unestimated"];
export const PLAN_BACKLOG_SIZES = ["S", "M", "L", "XL"];
const FILTER_TEXT = { all: "All", ready: "Ready", "needs-ac": "No AC", unestimated: "No estimate" };

export const PLAN_BACKLOG_ROWS = 15;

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

/** Search (title / number) -> the base set that filter counts are computed on. */
export function planSearchTickets(tickets, search) {
  const q = String(search || "").trim().toLowerCase().replace(/^#/, "");
  return (tickets || []).filter((t) =>
    !q || String(t.title || "").toLowerCase().includes(q) || String(t.number).includes(q));
}

/** Per-filter counts over the searched set (size is a separate dropdown). */
export function planBacklogCounts(tickets, search) {
  const base = planSearchTickets(tickets, search);
  return {
    all: base.length,
    ready: base.filter(planTicketHasAc).length,
    "needs-ac": base.filter((t) => !planTicketHasAc(t)).length,
    unestimated: base.filter((t) => !planTicketSize(t)).length,
  };
}

/** Search combined with one chip filter and an optional size ("" = any). */
export function planFilterTickets(tickets, search, filter, size = "") {
  return planSearchTickets(tickets, search).filter((t) => {
    if (size && planTicketSize(t) !== size) return false;
    if (filter === "unestimated") return !planTicketSize(t);
    if (filter === "ready") return planTicketHasAc(t);
    if (filter === "needs-ac") return !planTicketHasAc(t);
    return true;
  });
}

export function planBacklogRowHtml(t, repo = "") {
  const size = planTicketSize(t);
  const ac = planTicketHasAc(t)
    ? '<span class="plan-chip plan-chip--ok" data-chip="ac" data-ac="present">AC ✓</span>'
    : '<span class="plan-chip plan-chip--warn" data-chip="ac" data-ac="missing">no AC</span>';
  const sz = size
    ? `<span class="plan-chip plan-chip--size" data-chip="size" data-size="${size}">${size}</span>`
    : '<span class="plan-chip plan-chip--none" data-chip="size" data-size="">unsized</span>';
  const url = `https://github.com/${repo}/issues/${t.number}`;
  return `<div class="plan-bl-row" data-issue="${_esc(t.number)}">` +
    `<div class="plan-bl-main"><a class="plan-bl-link" href="${_esc(url)}" target="_blank" rel="noopener">` +
    `<span class="mono plan-ticket-num">#${_esc(t.number)}</span> ` +
    `<span class="plan-bl-title">${_esc(t.title)}</span></a>` +
    `<div class="plan-bl-chips">${ac}${sz}</div></div></div>`;
}

export function planBacklogListHtml(tickets, search, filter, size = "", repo = "") {
  const shown = planFilterTickets(tickets, search, filter, size);
  if (!shown.length) {
    const msg = (tickets || []).length ? "No tickets match your search." : "No backlog tickets.";
    return `<div class="plan-bl-empty" data-ref-role="empty">${msg}</div>`;
  }
  return shown.map((t) => planBacklogRowHtml(t, repo)).join("");
}

export function planBacklogFootHtml(state) {
  const n = planFilterTickets(state.tickets, state.search, state.filter, state.size).length;
  return `<div data-role="showing">Showing ${n} of ${state.tickets.length}</div>` +
    `<div class="plan-bl-foot-hint">To put tickets in a sprint, use Bulk create.</div>`;
}

export function planBacklogFiltersHtml(state) {
  const counts = planBacklogCounts(state.tickets, state.search);
  const chips = PLAN_BACKLOG_FILTERS.map((f) =>
    `<button type="button" class="plan-bl-chip${state.filter === f ? " is-active" : ""}" ` +
    `data-filter="${f}" aria-pressed="${state.filter === f}">${FILTER_TEXT[f]} ${counts[f]}</button>`).join("");
  const opts = ["", ...PLAN_BACKLOG_SIZES].map((z) =>
    `<option value="${z}"${state.size === z ? " selected" : ""}>${z ? "Size: " + z : "Size ▾"}</option>`).join("");
  return chips + `<select class="plan-bl-size" aria-label="Filter by size">${opts}</select>`;
}

export function planBacklogPanelHtml(state) {
  return `<aside class="plan-bl-panel" data-ref="plan.backlog-panel">` +
    `<div class="plan-bl-head"><b>Backlog</b><span class="plan-chip plan-chip--none" data-role="count">${state.tickets.length}</span>` +
    `<span class="plan-bl-sub">tickets not in a sprint</span></div>` +
    `<div class="plan-bl-controls"><input type="search" class="plan-bl-search" placeholder="Search number or title…" ` +
    `aria-label="Search backlog" value="${_esc(state.search)}">` +
    `<div class="plan-bl-chips-row" role="group" aria-label="Backlog filter" data-role="filters">${planBacklogFiltersHtml(state)}</div></div>` +
    `<div class="plan-bl-list" data-role="list">${planBacklogListHtml(state.tickets, state.search, state.filter, state.size, state.repo)}</div>` +
    `<div class="plan-bl-foot" data-role="foot">${planBacklogFootHtml(state)}</div>` +
    `</aside>`;
}

/** The single "+ New sprint" target shown in place of empty drafts (#2858). */
export function planNewSprintTargetHtml() {
  return `<div class="smgmt-sprint-unit plan-new-sprint" data-ref="plan.new-sprint" ` +
    `role="button" tabindex="0">+ New sprint</div>`;
}

const _state = { tickets: [], search: "", filter: "all", size: "", repo: "" };

function _mount() {
  return typeof document !== "undefined" ? document.getElementById("plan-backlog-mount") : null;
}

function _refreshList() {
  const m = _mount();
  if (!m) return;
  const list = m.querySelector('[data-role="list"]');
  if (list) planPatchHtml(list, planBacklogListHtml(_state.tickets, _state.search, _state.filter, _state.size, _state.repo));
  const count = m.querySelector('[data-role="count"]');
  if (count) count.textContent = String(_state.tickets.length);
  const foot = m.querySelector('[data-role="foot"]');
  if (foot) foot.innerHTML = planBacklogFootHtml(_state);
  const filters = m.querySelector('[data-role="filters"]');
  if (filters) filters.innerHTML = planBacklogFiltersHtml(_state);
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
    if (!(e.target.closest && e.target.closest(".plan-bl-size"))) return;
    _state.size = e.target.value;
    _refreshList();
  });
  doc.addEventListener("click", (e) => {
    const b = e.target.closest && e.target.closest(".plan-bl-chip[data-filter]");
    if (!b) return;
    _state.filter = b.dataset.filter;
    _refreshList();
  });
}
