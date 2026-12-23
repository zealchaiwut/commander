/* History failure drawer (issue #2505). Selectors: history.failure-drawer,
 * history.retry-mode, history.retry-actions.
 *
 * Opens from a failed ticket in History; shows steps / failure reason / log
 * excerpt from real endpoints, and offers retry (POST .../retry-child),
 * edit-spec-then-retry, and move-to-backlog. Vanilla JS, light theme.
 */

import { feedBodyHtml, feedToggleHtml, isRaw } from "../run/activity-feed.js";

const _esc = (s) =>
  String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const STEPS = ["coder", "tester"];

/** Child sprint the next retry lands in: `sprint-N.k`. */
export function retryTargetLabel(label) {
  const m = /^(sprint-\d+)(?:\.(\d+))?$/.exec(label || "");
  if (!m) return "";
  return `${m[1]}.${m[2] ? Number(m[2]) + 1 : 1}`;
}

/** UI mode → retry-child `mode`. */
export function modeToApi(mode) {
  return mode === "tester" ? "step" : "ticket";
}

/** Request body for retry-child; `note` omitted when blank. */
export function buildRetryBody(project, issue, mode, note) {
  const body = { project, tickets: [Number(issue)], mode: modeToApi(mode) };
  const n = (note || "").trim();
  if (n) body.note = n;
  return body;
}

/** Per-step status rows from dispatch outcomes for one ticket. */
export function deriveSteps(outcomes, issue) {
  const mine = (outcomes || []).filter((o) => Number(o.issue) === Number(issue));
  return STEPS.map((name) => {
    const o = mine.filter((x) => x.step === name).pop();
    if (!o) return { name, state: "pending", duration: null };
    return { name, state: o.ok ? "ok" : "failed", duration: o.duration_s };
  });
}

const KNOWN_CATEGORIES = [
  "coder-no-test-edits", "tests_failed", "design_docs_missing",
  "baseline_regression", "merge_conflict", "timeout", "lint_failed",
];

/** Split failure prose into gate/category chips + failing test ids. */
export function parseFailure(reason, log) {
  const text = `${reason || ""}\n${log || ""}`;
  const chips = [];
  const add = (c) => { if (c && !chips.includes(c)) chips.push(c); };
  for (const m of text.matchAll(/\bgate[:= ]+["']?([\w-]+)/gi)) add(m[1]);
  for (const c of KNOWN_CATEGORIES) if (text.includes(c)) add(c);
  const items = [];
  for (const m of text.matchAll(/(?:FAILED\s+)?((?:[\w./-]+\.py)::[\w:.\[\]-]+)/g)) {
    if (!items.includes(m[1])) items.push(m[1]);
  }
  return { chips, items };
}

/** Step the ticket failed at: first failed step, else inferred from the gate. */
export function failedAtStep(steps, chips) {
  const f = (steps || []).find((s) => s.state === "failed");
  if (f) return f.name;
  if ((chips || []).some((c) => /^coder/.test(c))) return "coder";
  return "tester";
}

async function _errMsg(r) {
  let msg = `HTTP ${r.status}`;
  try {
    const j = await r.json();
    if (j && j.detail) {
      msg = typeof j.detail === "string" ? j.detail : (j.detail.error || msg);
    }
  } catch (_) { /* keep */ }
  return msg;
}

const _dur = (s) => {
  const n = Number(s);
  if (s == null || !Number.isFinite(n)) return "";
  return n < 60 ? `${Math.round(n)}s` : `${Math.floor(n / 60)}m ${Math.round(n % 60)}s`;
};

/** Pure render of the drawer from state. */
export function drawerHtml(st) {
  const sel = st.mode || "tester";
  const { chips, items } = parseFailure(st.reason, st.log);
  const failedAt = failedAtStep(st.steps, chips);
  const stepsHtml = st.steps
    ? `<div><div class="fd-h">STEPS</div>${st.steps.map((s) => {
        const icon = s.state === "ok" ? "✓" : s.state === "failed" ? "✕" : "·";
        const txt = s.state === "pending" ? "skipped" : s.state === "ok" ? "done" : "failed";
        return `<div class="fd-step fd-${s.state}"><span class="fd-ico">${icon}</span><b>${_esc(s.name)}</b><span>${_esc(txt)}${s.duration != null ? " · " + _esc(_dur(s.duration)) : ""}</span><a class="fd-steplog" href="#" data-fd-log="${_esc(st.issue)}">log</a></div>`;
      }).join("")}</div>`
    : '<div class="fd-empty fd-nosteps">No run record was kept for this ticket.</div>';
  const chipsHtml = chips.length
    ? `<div class="fd-chips">${chips.map((c) => `<span class="fd-chip">${_esc(c)}</span>`).join("")}</div>` : "";
  const itemsHtml = items.length
    ? `<ul class="fd-items mono">${items.map((i) => `<li>${_esc(i)}</li>`).join("")}</ul>` : "";
  const prose = st.reason
    ? `<details class="fd-agent-output"><summary>Agent output</summary><div class="fd-reason">${_esc(st.reason)}</div></details>`
    : "";
  const reason = (chipsHtml || itemsHtml || prose)
    ? `${chipsHtml}${itemsHtml}${prose}`
    : '<div class="fd-empty">No failure reason recorded.</div>';
  const logLink = `<a class="fd-openlog" href="#" data-fd-log="${_esc(st.issue)}">Open full log</a>`;
  const log = st.log
    ? `<div class="fd-log-wrap"><div class="af-bar">${feedToggleHtml(isRaw())}</div><pre class="fd-log">${feedBodyHtml(st.log, isRaw())}</pre></div>`
    : '<div class="fd-empty">No log excerpt available.</div>';
  const noDetails = !st.steps && !chipsHtml && !itemsHtml && !prose && !st.log;
  const detailsHtml = noDetails
    ? '<div class="fd-empty" data-ref="history.failure-empty">No run record was kept for this ticket, and no failure details were recorded.</div>'
    : `${stepsHtml}
    <div><div class="fd-h">WHY IT FAILED</div>${reason}${logLink}${log}</div>`;
  const target = retryTargetLabel(st.sprint);
  const dis = st.pending ? " disabled" : "";
  const err = st.error ? `<div class="fd-error" role="alert">${_esc(st.error)}</div>` : "";
  const ok = st.done ? `<div class="fd-ok" role="status">${_esc(st.done)}</div>` : "";
  const editor = st.editing
    ? `<div class="fd-spec"><textarea class="fd-spec-text" aria-label="Ticket spec" rows="10"${dis}>${_esc(st.spec || "")}</textarea><div class="fd-spec-btns"><button type="button" class="btn pri fd-spec-save"${dis}>Save &amp; retry</button><button type="button" class="btn fd-spec-cancel"${dis}>Cancel</button></div></div>`
    : "";
  return `<aside data-ref="history.failure-drawer" class="fd-drawer" aria-label="Failure details for #${_esc(st.issue)}">
  <div class="fd-head"><span class="mono">#${_esc(st.issue)}</span><span>· ${_esc(st.sprint)}</span><span class="fd-failedat">Failed at ${_esc(failedAt)}</span><button type="button" class="btn sm fd-close" aria-label="Close details">✕</button>
    <h2>${_esc(st.title || "")}</h2></div>
  <div class="fd-body">
    ${detailsHtml}
    <fieldset data-ref="history.retry-mode" class="fd-mode"><legend class="fd-h">RETRY AS</legend>
      <label><input type="radio" name="fd-mode" value="tester"${sel === "tester" ? " checked" : ""}${dis}><span class="fd-opt"><b class="fd-label">Tester step only</b><small class="fd-desc">Re-run just the tester on the existing code.</small></span></label>
      <label><input type="radio" name="fd-mode" value="whole"${sel === "whole" ? " checked" : ""}${dis}><span class="fd-opt"><b class="fd-label">Whole ticket</b><small class="fd-desc">Re-run coder and tester from scratch.</small></span></label>
      <textarea class="fd-note" aria-label="Note for the agent (optional)" placeholder="Optional note for the agent" rows="2"${dis}>${_esc(st.note || "")}</textarea>
    </fieldset>
    <button type="button" class="btn pri fd-retry"${dis}>Retry in ${_esc(target ? target.replace(/^sprint-/, "Sprint ") : "next sprint")}</button>
    ${editor}${err}${ok}
  </div>
  <div data-ref="history.retry-actions" class="fd-actions">
    <div class="fd-row"><button type="button" class="btn fd-edit"${dis}>Edit spec &amp; retry</button><button type="button" class="btn fd-backlog"${dis}>Move to backlog</button></div>
    <div class="fd-helper">${_esc(target ? target.replace(/^sprint-/, "Sprint ") : "The next sprint")} is created for this retry and starts when you dispatch it.</div>
  </div>
</aside>`;
}

const _st = { open: false };
let _doc = null;
let _fetch = null;

function _root() {
  let el = _doc.getElementById("fd-root");
  if (!el) {
    el = _doc.createElement("div");
    el.id = "fd-root";
    _doc.body.appendChild(el);
  }
  return el;
}

// Raw/Feed toggle (activity-feed.js) asks the open drawer to repaint.
globalThis.__fdRepaint = () => { if (_st.open && _doc) _paint(); };

function _paint() {
  const root = _root();
  if (!_st.open) { root.innerHTML = ""; return; }
  // keep live form values across repaints
  const note = root.querySelector(".fd-note");
  if (note) _st.note = note.value;
  const spec = root.querySelector(".fd-spec-text");
  if (spec) _st.spec = spec.value;
  root.innerHTML = drawerHtml(_st);
}

export function closeFailureDrawer() {
  _st.open = false;
  if (_doc) _paint();
}

async function _json(url) {
  const r = await _fetch(url);
  if (!r.ok) throw new Error(await _errMsg(r));
  return r.json();
}

/** Open the drawer for a failed ticket and load its real data. */
export async function openFailureDrawer({ issue, sprint, project, title, reason, showLog }, f, doc) {
  _fetch = f || _fetch || globalThis.fetch.bind(globalThis);
  _doc = doc || _doc || globalThis.document;
  Object.keys(_st).forEach((k) => delete _st[k]);
  Object.assign(_st, {
    open: true, issue: Number(issue), sprint, project, title: title || "",
    reason: reason || "", mode: "tester", note: "", steps: null, log: "",
    showLog: !!showLog,
  });
  _paint();
  const q = `project=${encodeURIComponent(project)}`;
  const mine = _st.issue;
  const [runs, log] = await Promise.allSettled([
    _json(`/api/sprints/${encodeURIComponent(sprint)}/runs?${q}`),
    _json(`/api/sprints/${encodeURIComponent(sprint)}/issue/${mine}/log?${q}&tail_lines=${showLog ? 500 : 40}`),
  ]);
  if (!_st.open || _st.issue !== mine) return;
  if (log.status === "fulfilled" && log.value && log.value.found !== false) {
    _st.log = String(log.value.tail || "").trim();
  }
  if (runs.status === "fulfilled" && Array.isArray(runs.value)) {
    for (const r of runs.value) {
      if (r.kind !== "dispatch" || !r.run_id) continue;
      try {
        const d = await _json(`/api/sprints/dispatch/${encodeURIComponent(r.run_id)}`);
        if ((d.outcomes || []).some((o) => Number(o.issue) === mine)) {
          _st.steps = deriveSteps(d.outcomes, mine);
          break;
        }
      } catch (_) { /* try next run */ }
    }
  }
  if (_st.open && _st.issue === mine) _paint();
}

async function _post(url, method, payload) {
  const r = await _fetch(url, {
    method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(await _errMsg(r));
  return r.json().catch(() => ({}));
}

function _syncForm() {
  const root = _root();
  const checked = root.querySelector('input[name="fd-mode"]:checked');
  if (checked) _st.mode = checked.value;
  const note = root.querySelector(".fd-note");
  if (note) _st.note = note.value;
}

function _refresh() {
  try {
    if (typeof globalThis._histForceRefresh === "function") globalThis._histForceRefresh();
  } catch (_) { /* best effort */ }
}

/** POST retry-child. Disabled while in flight; on error keeps mode + note. */
export async function submitRetry() {
  if (!_st.open || _st.pending) return;
  _syncForm();
  _st.pending = true; _st.error = ""; _st.done = "";
  _paint();
  try {
    const res = await _post(
      `/api/sprints/${encodeURIComponent(_st.sprint)}/retry-child`, "POST",
      buildRetryBody(_st.project, _st.issue, _st.mode, _st.note));
    _st.done = `Queued #${_st.issue} for retry in ${res.child_label || retryTargetLabel(_st.sprint)}.`;
    _st.editing = false;
    _st.pending = false;
    _paint();
    _refresh();
    return true;
  } catch (e) {
    _st.error = e.message || "Retry failed";
    _st.pending = false;
    _paint();
    return false;
  }
}

export async function submitMoveToBacklog() {
  if (!_st.open || _st.pending) return;
  _st.pending = true; _st.error = "";
  _paint();
  try {
    await _post(`/api/issues/${_st.issue}/sprint-label`, "POST",
      { sprint_label: "backlog", project: _st.project });
    _refresh();
    closeFailureDrawer();
  } catch (e) {
    _st.error = e.message || "Move to backlog failed";
    _st.pending = false;
    _paint();
  }
}

async function _startEdit() {
  if (!_st.open || _st.pending) return;
  _syncForm();
  _st.pending = true; _st.error = "";
  _paint();
  try {
    const j = await _json(`/api/issues/${_st.issue}/body?project=${encodeURIComponent(_st.project)}`);
    _st.spec = j.body || "";
    _st.editing = true;
  } catch (e) {
    _st.error = e.message || "Could not load spec";
  }
  _st.pending = false;
  _paint();
}

async function _saveAndRetry() {
  if (!_st.open || _st.pending) return;
  _syncForm();
  const spec = _root().querySelector(".fd-spec-text");
  if (spec) _st.spec = spec.value;
  _st.pending = true; _st.error = "";
  _paint();
  try {
    await _post(`/api/issues/${_st.issue}/body`, "PUT", { body: _st.spec, project: _st.project });
  } catch (e) {
    _st.error = e.message || "Could not save spec";
    _st.pending = false;
    _paint();
    return;
  }
  _st.pending = false;
  await submitRetry();
}

/** Failure drawer opens only for failed tickets; an absent status (history/board rows) is allowed. */
export function isFailedStatus(status) {
  return status === undefined || status === null || status === "" || status === "failed";
}

export function failureDrawerInit(doc = globalThis.document, f = globalThis.fetch) {
  if (!doc || doc.__failureDrawerInit) return;
  doc.__failureDrawerInit = true;
  _doc = doc;
  _fetch = f ? f.bind(globalThis) : null;
  doc.addEventListener("click", (e) => {
    const t = e.target;
    if (!t || !t.closest) return;
    if (t.closest(".fd-close")) return closeFailureDrawer();
    if (t.closest(".fd-retry")) return void submitRetry();
    if (t.closest(".fd-backlog")) return void submitMoveToBacklog();
    if (t.closest(".fd-edit")) return void _startEdit();
    if (t.closest(".fd-spec-save")) return void _saveAndRetry();
    if (t.closest(".fd-spec-cancel")) { _st.editing = false; return _paint(); }
    const lg = t.closest("[data-fd-log]");
    if (lg) {
      if (e.preventDefault) e.preventDefault();
      if (!isFailedStatus(lg.dataset.fdStatus)) return; // only failed tickets open the drawer
      if (_st.open && String(_st.issue) === String(lg.dataset.fdLog)) {
        return void openFailureDrawer({
          issue: _st.issue, sprint: _st.sprint, project: _st.project,
          title: _st.title, reason: _st.reason, showLog: true,
        });
      }
      return void openFailureDrawer({
        issue: lg.dataset.fdLog, sprint: lg.dataset.fdSprint,
        project: lg.dataset.fdProject, title: lg.dataset.fdTitle,
        reason: lg.dataset.fdReason, showLog: true,
      });
    }
    const row = t.closest("[data-fd-issue]");
    if (row && !t.closest("a")) {
      openFailureDrawer({
        issue: row.dataset.fdIssue, sprint: row.dataset.fdSprint,
        project: row.dataset.fdProject, title: row.dataset.fdTitle,
        reason: row.dataset.fdReason,
      });
    }
  });
  doc.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && _st.open) closeFailureDrawer();
    const row = e.target && e.target.closest && e.target.closest("[data-fd-issue]");
    if (row && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); row.click(); }
  });
  doc.addEventListener("change", () => { if (_st.open) _syncForm(); });
}
