/* Autopilot banner + inline repairs on the Run tab (issue #3028).
 * Design refs: docs/design/commander-ui-revamp/AP-Run.html — ap.banner, ap.inline-repair.
 * Data rides the shared /api/status poll (project entry `autopilot`); the repair
 * log is refetched only when that summary's repair count or run id changes — no own timer.
 */

const TOKEN_KEY = "commander_api_token";
const _esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export function sprintNumber(label) {
  const m = /(\d+(?:\.\d+)?)$/.exec(label || "");
  return m ? m[1] : String(label || "");
}

export function hhmm(iso) {
  const d = new Date(iso);
  if (!iso || Number.isNaN(d.getTime())) return "";
  return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
}

/** Banner for a project's autopilot summary ({position, last_merge, stop_at, repairs, status, autopilot_id}). */
export function bannerHtml(ap, project = "") {
  if (!ap) return "";
  const pos = ap.position || {};
  const stopping = ap.status === "stopping";
  const paused = ap.status === "paused";
  const parts = [`<span data-ref="ap.banner.queue">${_esc(project ? project + " queue" : "Queue")} · sprint ${_esc(pos.x)} of ${_esc(pos.y)}</span>`];
  if (ap.last_merge && ap.last_merge.sprint) {
    const at = hhmm(ap.last_merge.at);
    parts.push(`<span data-ref="ap.banner.last-merge">Sprint ${_esc(sprintNumber(ap.last_merge.sprint))} merged into develop${at ? " " + _esc(at) : ""}</span>`);
  }
  const stop = hhmm(ap.stop_at);
  if (stop) parts.push(`<span data-ref="ap.banner.stop-time">stops starting new work at ${_esc(stop)}</span>`);
  const n = Number(ap.repairs) || 0;
  parts.push(`<span data-ref="ap.banner.repairs">${n} repair${n === 1 ? "" : "s"} so far</span>`);
  if (stopping) parts.push(`<b data-ref="ap.banner.stopping">stopping after current step</b>`);
  else if (paused) parts.push(`<b data-ref="ap.banner.paused">paused</b>`);
  const btn = (action, text, extra = "") =>
    `<button class="btn sm ap-bn-btn" type="button" data-action="${action}" data-id="${_esc(ap.autopilot_id)}"${stopping ? " disabled" : ""}${extra}>${text}</button>`;
  return `<div class="ap-banner" data-ref="ap.banner" data-status="${_esc(ap.status || "running")}" ` +
    `style="background:#1E1B4B;color:#E0E7FF;padding:12px 32px;display:flex;align-items:center;gap:14px;flex-wrap:wrap">` +
    `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#C7D2FE" stroke-width="2" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>` +
    `<b style="color:#fff">Autopilot</b>` +
    parts.join('<span style="opacity:.6">·</span>') +
    `<div style="margin-left:auto;display:flex;gap:8px">` +
    `<a class="btn sm" href="/autopilot/${encodeURIComponent(ap.autopilot_id)}" data-ref="ap.banner.open">Open night</a>` +
    btn(paused ? "resume" : "pause", paused ? "Resume" : "Pause") +
    btn("stop", "Stop") + `</div></div>`;
}

const KIND_TEXT = {
  quarantine: "quarantined failing tests", revert: "reverted a culprit merge", park: "parked the ticket",
  fixer: "applied a small fix", retry: "retried the ticket", infra: "retried after an infrastructure error",
  gate: "re-ran a flaky gate", rebase: "rebased the branch",
};

export function repairText(a) {
  const d = a.detail || {};
  if (d.text) return String(d.text);
  const base = KIND_TEXT[a.kind] || String(a.kind || "repaired");
  const ids = Array.isArray(d.ids) && d.ids.length ? ` (${d.ids.length})` : "";
  return `Autopilot ${base}${ids}`;
}

/** One inline repair row (ap.inline-repair): icon, text, proof link, undo for undoable kinds. */
export function repairRowHtml(a) {
  const link = (a.evidence_links || [])[0];
  const href = link && typeof link === "object" ? (link.url || link.href) : link;
  const undone = !!a.undone_at;
  return `<div class="ap-repair" data-ref="ap.inline-repair" data-id="${_esc(a.id)}" data-kind="${_esc(a.kind)}" ` +
    `style="margin-top:6px;display:flex;align-items:center;gap:8px;font-size:12px;background:#EEF2FF;border:1px solid #C7D2FE;color:#3730A3;border-radius:6px;padding:5px 8px">` +
    `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.6 2.6-2.4-.6-.6-2.4z"/></svg>` +
    `<span style="flex:1">${_esc(repairText(a))}${undone ? " · undone" : ""}</span>` +
    (href ? `<a href="${_esc(href)}" target="_blank" rel="noopener" data-ref="ap.inline-repair.proof">proof</a>` : "") +
    (a.undoable && !undone ? `<a href="#" class="ap-undo" data-ref="ap.inline-repair.undo" data-action-id="${_esc(a.id)}">undo</a>` : "") +
    `</div>`;
}

/** Repairs for one ticket row, or (ticket == null) the sprint-level ones. */
export function repairsFor(actions, { project, sprint, ticket = null }) {
  return (actions || []).filter((a) =>
    (project === undefined || !a.project || a.project === project) && (!a.sprint || a.sprint === sprint) &&
    (ticket === null ? a.ticket == null : Number(a.ticket) === Number(ticket)));
}

export const repairsHtml = (list) => (list || []).map(repairRowHtml).join("");

// ── DOM driver ──────────────────────────────────────────────────────────────
const _s = { ap: null, project: "", actions: [], key: null, repaint: null, error: "" };

export function getActions() { return _s.actions; }
export function onRepairsChange(fn) { _s.repaint = fn; }

function _token() { try { return globalThis.localStorage.getItem(TOKEN_KEY) || ""; } catch (_) { return ""; } }

async function _post(url, f = globalThis.fetch) {
  const headers = _token() ? { Authorization: "Bearer " + _token() } : {};
  const r = await f(url, { method: "POST", headers });
  if (!r.ok) {
    let msg = `HTTP ${r.status}`;
    try { const j = await r.json(); if (j && j.detail) msg = String(j.detail); } catch (_) { /* keep */ }
    throw new Error(msg);
  }
  return r;
}

function _paint() {
  const m = typeof document !== "undefined" ? document.getElementById("ap-banner-mount") : null;
  if (!m) return;
  m.innerHTML = bannerHtml(_s.ap, _s.project) +
    (_s.error ? `<div role="alert" style="padding:6px 32px;color:var(--red);font-size:12px">${_esc(_s.error)}</div>` : "");
}

async function _loadActions(id, f) {
  try {
    const r = await f(`/api/autopilot/${encodeURIComponent(id)}/actions?limit=500`);
    if (r.ok) _s.actions = (await r.json()).actions || [];
  } catch (_) { /* keep last good */ }
  if (_s.repaint) _s.repaint();
}

/** Called with each shared status snapshot. */
export function apBannerUpdate(st, f = globalThis.fetch) {
  const p = ((st && st.projects) || [])[0];
  const ap = (p && p.autopilot) || null;
  _s.ap = ap;
  _s.project = (p && (p.name || p.project || "")) || "";
  if (_s.project.indexOf("/") >= 0) _s.project = _s.project.split("/").pop();
  _paint();
  const key = ap ? `${ap.autopilot_id}:${ap.repairs}` : null;
  if (key !== _s.key) {
    _s.key = key;
    if (ap) _loadActions(ap.autopilot_id, f);
    else if (_s.actions.length) { _s.actions = []; if (_s.repaint) _s.repaint(); }
  }
}

export async function apBannerAction(action, id, f = globalThis.fetch, confirmFn = globalThis.confirm) {
  if (action === "stop" && confirmFn && !confirmFn("Finish the current step, then stop?")) return false;
  _s.error = "";
  try {
    await _post(`/api/autopilot/${encodeURIComponent(id)}/${action}`, f);
    if (action === "stop" && _s.ap) _s.ap = { ..._s.ap, status: "stopping" };
    else if (_s.ap) _s.ap = { ..._s.ap, status: action === "pause" ? "paused" : "running" };
  } catch (e) { _s.error = `Could not ${action}: ${e.message}`; }
  _paint();
  const cs = globalThis.commanderStatus;
  if (cs && cs.refresh) cs.refresh();
  return true;
}

export async function apUndo(actionId, f = globalThis.fetch) {
  try {
    await _post(`/api/repairs/${encodeURIComponent(actionId)}/undo`, f);
    const a = _s.actions.find((x) => String(x.id) === String(actionId));
    if (a) a.undone_at = new Date().toISOString();
  } catch (e) { _s.error = `Could not undo: ${e.message}`; _paint(); }
  if (_s.repaint) _s.repaint();
}

export function apBannerInit(doc = globalThis.document) {
  if (!doc || doc.__apBannerInit) return;
  doc.__apBannerInit = true;
  doc.addEventListener("click", (e) => {
    const b = e.target.closest && e.target.closest(".ap-bn-btn");
    if (b && !b.disabled) return void apBannerAction(b.dataset.action, b.dataset.id);
    const u = e.target.closest && e.target.closest(".ap-undo");
    if (u) { e.preventDefault(); apUndo(u.dataset.actionId); }
  });
  const cs = globalThis.commanderStatus;
  if (cs && cs.subscribe) cs.subscribe((st) => apBannerUpdate(st));
}
