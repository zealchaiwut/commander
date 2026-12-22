/* "Run overnight" sheet + desktop dispatch autopilot checkbox (issue #3027).
 * Design refs: docs/design/commander-ui-revamp/AP-Sheet.html, AP-M-Dispatch.html.
 *   ap.sheet ap.queues ap.estimate ap.stop ap.repair-switches ap.limits ap.footer
 *   ap.m-checkbox ap.m-queue (desktop dispatch sheet)
 * Data: POST /api/autopilot/preview (queues + est_lanes); start: POST /api/autopilot.
 * Never remembered: every open builds fresh state from server defaults (nothing persisted).
 */

const TOKEN_KEY = "commander_api_token";
const COLORS = ["#3B82F6", "#8B5CF6", "#F59E0B", "#10B981", "#EC4899"];

const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export function sprintNum(label) {
  const m = /(\d+(?:\.\d+)?)$/.exec(label || "");
  return m ? m[1] : String(label || "");
}

/** Readiness chip for a preview row: {text, kind} (kind: ready|warn|running). */
export function chipFor(row) {
  if (row.readiness === "running_joins_first") return { text: "Running · joins as first", kind: "running" };
  if (row.readiness === "fix_first") {
    const r = row.reason || "";
    const text = r === "missing acceptance criteria" ? "Missing AC · fix first" : (r ? r + " · fix first" : "Fix first");
    return { text, kind: "warn" };
  }
  if (row.readiness === "excluded") return { text: row.reason || "Not ready", kind: "excluded" };
  return { text: "Ready", kind: "ready" };
}

/** Sprints that will run: checked rows of included projects, in shown order. */
export function selectedProjects(groups) {
  return groups
    .filter((g) => g.included)
    .map((g) => ({ project: g.project, sprints: g.rows.filter((r) => r.checked).map((r) => r.label) }))
    .filter((p) => p.sprints.length);
}

export function countSprints(groups) {
  return selectedProjects(groups).reduce((n, p) => n + p.sprints.length, 0);
}

/** Policy overrides sent to preview/start (limits + repairs + stop time). */
export function buildPolicy(st) {
  return {
    stop_at: st.stopAt,
    repairs: { L0: !!st.repairs.L0, L1: !!st.repairs.L1, L2: !!st.repairs.L2, L3_fixer: !!st.repairs.L3_fixer },
    max_attempts_per_ticket: Number(st.limits.attempts),
    max_quarantines_per_queue: Number(st.limits.quarantines),
    max_reverts_per_sprint: Number(st.limits.reverts),
  };
}

export function requestBody(st) {
  return { projects: selectedProjects(st.groups), policy: buildPolicy(st) };
}

/** Next occurrence of HH:MM after `now` (local time), as a Date. */
export function stopDate(stopAt, now = new Date()) {
  const [h, m] = String(stopAt || "07:00").split(":").map(Number);
  const d = new Date(now);
  d.setHours(h || 0, m || 0, 0, 0);
  if (d <= now) d.setDate(d.getDate() + 1);
  return d;
}

/** Lane blocks as % of the now→stop axis. */
export function laneBlocks(lane, now, stop) {
  const span = Math.max(1, stop - now);
  return (lane || []).map((b) => {
    const s = Math.max(0, (new Date(b.start) - now) / span * 100);
    const e = Math.min(100, (new Date(b.end) - now) / span * 100);
    return { sprint: b.sprint, left: s, width: Math.max(0, e - s) };
  });
}

function hhmm(d) { return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0"); }

function getToken() { try { return globalThis.localStorage.getItem(TOKEN_KEY) || ""; } catch (_) { return ""; } }

async function api(fetchFn, url, body, write) {
  const headers = { "Content-Type": "application/json" };
  if (write && getToken()) headers.Authorization = "Bearer " + getToken();
  const r = await fetchFn(url, { method: "POST", headers, body: JSON.stringify(body) });
  const j = await r.json().catch(() => null);
  if (!r.ok) {
    const d = j && j.detail;
    const msg = typeof d === "string" ? d : (r.status === 401 || r.status === 403 ? "API token missing or invalid" : "Request failed");
    throw new Error(msg);
  }
  return j;
}

/** Fresh state from server defaults — never from storage. */
export async function loadDefaults(fetchFn = globalThis.fetch) {
  let d = {};
  try { const r = await fetchFn("/api/autopilot/defaults"); if (r.ok) d = await r.json(); } catch (_) { /* defaults below */ }
  const rp = d.repairs || {};
  return {
    stopAt: d.stop_at || "07:00",
    repairs: { L0: rp.L0 !== false, L1: rp.L1 !== false, L2: rp.L2 !== false, L3_fixer: rp.L3_fixer !== false },
    limits: {
      attempts: d.max_attempts_per_ticket || 3,
      quarantines: d.max_quarantines_per_queue || 20,
      reverts: d.max_reverts_per_sprint || 2,
    },
  };
}

/** Merge a preview response into the groups, keeping local order/checked state. */
export function mergePreview(groups, resp) {
  const byProject = new Map((resp.queues || []).map((q) => [q.project, q]));
  groups.forEach((g) => {
    const q = byProject.get(g.project);
    if (!q) return;
    const info = new Map(q.sprints.map((s) => [s.label, s]));
    g.rows.forEach((r) => { const s = info.get(r.label); if (s) { r.readiness = s.readiness; r.reason = s.reason; } });
  });
  return groups;
}

/** Build groups from the first all_ready preview. */
export function groupsFromPreview(resp, names = {}) {
  return (resp.queues || []).map((q, i) => {
    const rows = q.sprints.map((s) => ({
      label: s.label, readiness: s.readiness, reason: s.reason || "",
      checked: s.readiness !== "excluded",
    }));
    const runnable = rows.some((r) => r.checked);
    return { project: q.project, name: names[q.project] || q.project.split("/").pop(), color: COLORS[i % COLORS.length],
      rows, included: runnable, notReadyReason: runnable ? "" : (rows[0] && rows[0].reason) || "no ready sprints" };
  });
}

// ── rendering ────────────────────────────────────────────────────────────────
function rowHtml(g, r, i) {
  const chip = chipFor(r), running = r.readiness === "running_joins_first";
  const cls = { ready: "background:#DCFCE7;color:#166534", warn: "background:#FEF3C7;color:#92400E",
    running: "background:#DBEAFE;color:#1E40AF", excluded: "background:#F4F4F5;color:#52525B" }[chip.kind];
  return `<div class="aps-row" data-ref="ap.queue-row" data-project="${esc(g.project)}" data-label="${esc(r.label)}"${running ? "" : ' draggable="true"'}>
    <span class="aps-grip" aria-hidden="true">⋮⋮</span>
    <input type="checkbox" data-act="row" ${r.checked ? "checked" : ""}${running ? " disabled" : ""} aria-label="${running ? "Sprint " + esc(sprintNum(r.label)) + " already running" : "Include Sprint " + esc(sprintNum(r.label))}">
    <span class="aps-mono aps-dim" style="width:14px">${i + 1}</span><b>Sprint ${esc(sprintNum(r.label))}</b>
    <span class="aps-chip" style="${cls};margin-left:auto">${esc(chip.text)}</span></div>`;
}

export function queuesHtml(st) {
  return st.groups.map((g) => {
    const head = `<div class="aps-row aps-grp"><input type="checkbox" data-act="group" ${g.included ? "checked" : ""}${g.rows.some((r) => r.readiness !== "excluded") ? "" : " disabled"} aria-label="Include ${esc(g.name)}">
      <span class="aps-sw" style="background:${g.color}"></span><b>${esc(g.name)}</b>
      <span class="aps-dim">${g.rows.filter((r) => r.checked).length} sprints</span></div>`;
    if (!g.included && !g.rows.some((r) => r.readiness !== "excluded")) {
      return `<div data-project-group="${esc(g.project)}">${head.replace('class="aps-row aps-grp"', 'class="aps-row aps-grp aps-off"')}
        <div class="aps-row aps-off">Not ready: ${esc(g.notReadyReason)} <span style="margin-left:auto">excluded</span></div></div>`;
    }
    return `<div data-project-group="${esc(g.project)}">${head}${g.rows.map((r, i) => rowHtml(g, r, i)).join("")}</div>`;
  }).join("");
}

export function estimateHtml(st, now = new Date()) {
  const stop = stopDate(st.stopAt, now);
  const lanes = (st.preview && st.preview.est_lanes) || {};
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => hhmm(new Date(now.getTime() + (stop - now) * f)));
  const rows = st.groups.filter((g) => g.included && lanes[g.project]).map((g) => {
    const blocks = laneBlocks(lanes[g.project], now, stop).map((b, i) =>
      `<div title="Sprint ${esc(sprintNum(b.sprint))}" style="position:absolute;left:${b.left}%;width:${b.width}%;top:0;bottom:0;background:${g.color};opacity:${i % 2 ? .6 : 1}"></div>`).join("");
    return `<span style="font-weight:600">${esc(g.name)}</span><div class="aps-lane">${blocks}</div>`;
  }).join("");
  return `<div class="aps-sec">Estimated night</div><div class="aps-est">
    <span></span><div class="aps-axis aps-mono">${ticks.map((t) => `<span>${t}</span>`).join("")}</div>${rows}</div>
    <div class="aps-note">Queues share the ICA slots, so some steps wait for a free slot. Estimates include that.</div>`;
}

const SWITCHES = [
  ["L0", "Retry infra failures, re-run held gates"],
  ["L1", "Quarantine tests already failing on develop, or flaky"],
  ["L2", "Retry tickets, revert the ticket that broke the suite"],
  ["L3_fixer", "Fixer agent for small fixes (≤ 200 lines)"],
];

function switchesHtml(st, only) {
  return SWITCHES.filter(([k]) => !only || k === only).map(([k, t]) =>
    `<label class="aps-row"><span style="flex:1">${esc(t)}</span><input type="checkbox" role="switch" data-switch="${k}" ${st.repairs[k] ? "checked" : ""}></label>`).join("");
}

function limitsHtml(st) {
  const f = (k, t) => `<label class="aps-lim">${t}<input type="number" min="1" data-limit="${k}" value="${esc(st.limits[k])}"></label>`;
  return `<details data-ref="ap.limits" class="aps-box"><summary><b>Limits</b> <span class="aps-dim">· ${esc(st.limits.attempts)} attempts per ticket · ${esc(st.limits.quarantines)} quarantines per queue · ${esc(st.limits.reverts)} reverts per sprint</span></summary>
    <div class="aps-limits">${f("attempts", "Attempts per ticket")}${f("quarantines", "Quarantines per queue")}${f("reverts", "Reverts per sprint")}</div></details>`;
}

function stopHtml(st) {
  return `<div data-ref="ap.stop"><div class="aps-sec">Stop</div><label class="aps-box aps-inline">Stop starting new work at
    <input type="time" data-act="stop" value="${esc(st.stopAt)}"></label>
    <div class="aps-note">The current step always finishes. Also pauses at 90% usage. A project's queue stops if a sprint merges nothing.</div></div>`;
}

const FOOT_INFO = "Merges into develop: yes · UAT deploy: no · Sign-off: you, in the morning<br>Notifies you on stop, parked tickets and the morning report.";

export function startLabel(st) { const n = countSprints(st.groups); return `Start autopilot · ${n} sprint${n === 1 ? "" : "s"}`; }

export function sheetHtml(st) {
  return `<div class="aps-scrim" data-act="close"></div>
  <section data-ref="ap.sheet" class="aps-sheet" role="dialog" aria-modal="true" aria-label="Run overnight">
    <header class="aps-head"><div style="flex:1"><h2>Run overnight</h2><p>Autopilot runs each project's sprints in order, repairs small failures, merges green sprints into develop and leaves UAT sign-off for the morning. Nothing touches master or prd.</p></div>
    <button type="button" class="aps-btn" data-act="close" aria-label="Close" style="border:0">✕</button></header>
    <div class="aps-body">
      <div data-ref="ap.queues"><div class="aps-sec">Queues · one per project, run in parallel</div><div class="aps-box aps-list" data-slot="queues">${queuesHtml(st)}</div></div>
      <div data-ref="ap.estimate" data-slot="estimate">${estimateHtml(st)}</div>
      <div class="aps-two">${stopHtml(st)}
        <div data-ref="ap.repair-switches"><div class="aps-sec">Automatic repairs</div><div class="aps-box">${switchesHtml(st)}</div></div></div>
      ${limitsHtml(st)}
      <div class="aps-err" role="alert" hidden></div>
    </div>
    <footer data-ref="ap.footer" class="aps-foot"><div class="aps-note" style="margin:0">${FOOT_INFO}</div>
      <button type="button" class="aps-btn" data-act="close" style="margin-left:auto">Cancel</button>
      <button type="button" class="aps-btn aps-pri" data-act="start">${esc(startLabel(st))}</button></footer></section>`;
}

/** Desktop dispatch sheet: autopilot checkbox (off) + queue when checked. */
export function dispatchSheetHtml(st, ctx) {
  const n = sprintNum(ctx.label);
  const queue = st.autopilot ? `<div data-ref="ap.m-queue" class="aps-box aps-queue">
      <div class="aps-list" data-slot="queues">${queuesHtml(st)}</div>
      ${stopHtml(st)}<div class="aps-box" style="margin-top:8px">${switchesHtml(st, "L3_fixer")}</div></div>` : "";
  const confirm = st.autopilot ? startLabel(st) : "Run Sprint " + n;
  return `<div class="aps-scrim" data-act="close"></div>
  <section data-ref="dispatch.sheet" class="aps-sheet aps-narrow" role="dialog" aria-modal="true" aria-label="Run Sprint ${esc(n)}">
    <header class="aps-head"><div style="flex:1"><h2>Run Sprint ${esc(n)}</h2></div>
    <button type="button" class="aps-btn" data-act="close" aria-label="Close" style="border:0">✕</button></header>
    <div class="aps-body">
      <label data-ref="ap.m-checkbox" class="aps-box aps-inline"><input type="checkbox" data-act="autopilot" ${st.autopilot ? "checked" : ""}>
        <span><b>Autopilot (overnight)</b><br><span class="aps-dim">Run this project's ready sprints in order, repair small failures, merge green sprints into develop.</span></span></label>
      ${queue}<div class="aps-err" role="alert" hidden></div></div>
    <footer class="aps-foot"><button type="button" class="aps-btn" data-act="close" style="margin-left:auto">Cancel</button>
      <button type="button" class="aps-btn aps-pri" data-act="confirm">${esc(confirm)}</button></footer></section>`;
}

const CSS = `.aps-root{position:fixed;inset:0;z-index:2000;font:13px/1.4 Inter,system-ui,sans-serif;color:#18181B}
.aps-scrim{position:absolute;inset:0;background:rgba(24,24,27,.42)}
.aps-sheet{position:absolute;left:50%;top:40px;transform:translateX(-50%);width:min(760px,calc(100% - 32px));max-height:calc(100vh - 80px);background:#fff;border-radius:14px;box-shadow:0 24px 64px rgba(0,0,0,.25);display:flex;flex-direction:column}
.aps-narrow{width:min(560px,calc(100% - 32px))}
.aps-head{padding:20px 24px 14px;border-bottom:1px solid #E4E4E7;display:flex;gap:12px}.aps-head h2{margin:0;font-size:19px}.aps-head p{margin:4px 0 0;color:#52525B}
.aps-body{padding:16px 24px;overflow:auto;display:flex;flex-direction:column;gap:18px}
.aps-foot{padding:14px 24px;border-top:1px solid #E4E4E7;display:flex;align-items:center;gap:12px;background:#FAFAFA;border-radius:0 0 14px 14px}
.aps-sec{font-size:12px;font-weight:600;color:#52525B;margin:0 0 8px}.aps-dim{color:#71717A}.aps-mono{font-family:'JetBrains Mono',ui-monospace,monospace}
.aps-box{border:1px solid #E4E4E7;border-radius:10px;padding:10px 12px}.aps-list{padding:0;overflow:hidden}
.aps-row{display:flex;align-items:center;gap:10px;padding:9px 12px;border-top:1px solid #F0F0F2}.aps-row:first-child{border-top:0}
.aps-grp{background:#FAFAFA}.aps-off{color:#71717A}.aps-grip{color:#A1A1AA;cursor:grab}.aps-row.aps-drop{box-shadow:inset 0 2px 0 #18181B}
.aps-sw{width:9px;height:9px;border-radius:2px;flex:none}
.aps-chip{font:500 11px Inter,sans-serif;padding:2px 8px;border-radius:999px;white-space:nowrap}
.aps-lane{height:10px;border-radius:5px;background:#E4E4E7;position:relative;overflow:hidden}
.aps-est{display:grid;grid-template-columns:90px minmax(0,1fr);gap:8px 12px;align-items:center;font-size:12px}
.aps-axis{display:flex;justify-content:space-between;color:#71717A}.aps-note{font-size:12px;color:#52525B;margin-top:6px;line-height:1.5}
.aps-two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}.aps-inline{display:flex;align-items:center;gap:10px}
.aps-limits{display:flex;gap:12px;margin-top:10px;flex-wrap:wrap}.aps-lim{display:flex;flex-direction:column;gap:4px;font-size:12px}.aps-lim input{width:90px}
.aps-btn{font:500 13px Inter,sans-serif;height:34px;padding:0 14px;border-radius:7px;border:1px solid #D4D4D8;background:#fff;cursor:pointer}
.aps-pri{background:#18181B;border-color:#18181B;color:#fff}.aps-btn[disabled]{opacity:.5;cursor:not-allowed}
.aps-err{color:#B91C1C}.aps-err[hidden]{display:none}.aps-queue{display:flex;flex-direction:column;gap:10px}
.plan-overnight-bar{display:flex;justify-content:flex-end;padding:0 0 10px}`;

/** Controller. `deps` = {doc, fetch, toast, onStarted}; injectable for tests. */
export function createAutopilotSheet(deps = {}) {
  const doc = deps.doc || globalThis.document;
  const fetchFn = deps.fetch || ((...a) => globalThis.fetch(...a));
  const toast = deps.toast || ((m) => { if (typeof globalThis._smgmtShowToast === "function") globalThis._smgmtShowToast(m); });
  let root = null, st = null, ctx = null, seq = 0, timer = null, dragged = null;

  const q = (s) => root && root.querySelector(s);
  const setErr = (m) => { const e = q(".aps-err"); if (e) { e.textContent = m || ""; e.hidden = !m; } };

  function paint() {
    if (!root) return;
    const qs = q('[data-slot="queues"]'); if (qs) qs.innerHTML = queuesHtml(st);
    const es = q('[data-slot="estimate"]'); if (es) es.innerHTML = estimateHtml(st);
    const sb = q('[data-act="start"],[data-act="confirm"]');
    if (sb && !st.pending) {
      sb.textContent = ctx ? (st.autopilot ? startLabel(st) : "Run Sprint " + sprintNum(ctx.label)) : startLabel(st);
      const needTok = (!ctx || st.autopilot) && !getToken();
      sb.disabled = ((!ctx || st.autopilot) && countSprints(st.groups) === 0) || needTok;
      sb.title = needTok ? "API token needed (set it once in this browser)" : "";
    }
  }

  async function refreshPreview() {
    const body = requestBody(st);
    if (!body.projects.length) { st.preview = null; paint(); return; }
    const my = ++seq;
    try {
      const resp = await api(fetchFn, "/api/autopilot/preview", body, false);
      if (my !== seq || !st) return;
      st.preview = resp; mergePreview(st.groups, resp); setErr(""); paint();
    } catch (e) { if (my === seq && st) setErr(e.message); }
  }
  function schedulePreview() {
    paint();
    if (timer) clearTimeout(timer);
    timer = setTimeout(refreshPreview, deps.debounceMs == null ? 250 : deps.debounceMs);
  }

  function close() {
    if (!root) return;
    if (timer) clearTimeout(timer);
    doc.removeEventListener("keydown", onKey, true);
    root.remove(); root = null; st = null; ctx = null; seq++;
  }
  function onKey(ev) { if (ev.key === "Escape") { ev.preventDefault(); close(); } }

  async function start() {
    if (!st || st.pending) return false;
    const body = requestBody(st);
    if (!body.projects.length) return false;
    st.pending = true; setErr("");
    try {
      const res = await api(fetchFn, "/api/autopilot", body, true);
      close(); toast("Autopilot started · " + body.projects.reduce((n, p) => n + p.sprints.length, 0) + " sprints");
      try { doc.dispatchEvent(new globalThis.CustomEvent("commander:autopilot-started", { detail: res })); } catch (_) { /* optional */ }
      if (deps.onStarted) deps.onStarted(res);
      return res;
    } catch (e) { if (st) { st.pending = false; setErr(e.message); paint(); } return false; }
  }

  function onClick(ev) {
    const t = ev.target.closest && ev.target.closest("[data-act]");
    if (!t) return;
    const a = t.getAttribute("data-act");
    if (a === "close") close();
    else if (a === "start") start();
    else if (a === "confirm") {
      if (st.autopilot) start();
      else { const l = ctx.label; close(); if (typeof globalThis.smgmtRunSprint === "function") globalThis.smgmtRunSprint(l, { confirmed: true }); }
    }
  }
  function onChange(ev) {
    const t = ev.target, a = t.getAttribute && t.getAttribute("data-act");
    if (t.getAttribute && t.getAttribute("data-switch")) { st.repairs[t.getAttribute("data-switch")] = t.checked; schedulePreview(); return; }
    if (t.getAttribute && t.getAttribute("data-limit")) {
      st.limits[t.getAttribute("data-limit")] = Math.max(1, parseInt(t.value, 10) || 1); schedulePreview(); return;
    }
    if (a === "stop") { if (t.value) st.stopAt = t.value; schedulePreview(); return; }
    if (a === "autopilot") {
      st.autopilot = t.checked;
      if (st.autopilot && !st.groups.length) loadDispatchQueue().then(rerender); else rerender();
      return;
    }
    const proj = t.closest && t.closest("[data-project-group]");
    if (!proj) return;
    const g = st.groups.find((x) => x.project === proj.getAttribute("data-project-group"));
    if (!g) return;
    if (a === "group") { g.included = t.checked; schedulePreview(); return; }
    if (a === "row") {
      const row = g.rows.find((r) => r.label === t.closest("[data-label]").getAttribute("data-label"));
      if (row) row.checked = t.checked;
      schedulePreview();
    }
  }
  function onDragStart(ev) { const r = ev.target.closest && ev.target.closest("[data-ref='ap.queue-row']"); if (r) { dragged = { project: r.dataset.project, label: r.dataset.label }; if (ev.dataTransfer) ev.dataTransfer.effectAllowed = "move"; } }
  function onDragOver(ev) { const r = ev.target.closest && ev.target.closest("[data-ref='ap.queue-row']"); if (dragged && r && r.dataset.project === dragged.project) ev.preventDefault(); }
  function onDrop(ev) {
    const r = ev.target.closest && ev.target.closest("[data-ref='ap.queue-row']");
    if (!dragged || !r || r.dataset.project !== dragged.project) return;
    ev.preventDefault();
    const g = st.groups.find((x) => x.project === dragged.project);
    if (g) moveRow(g, dragged.label, r.dataset.label);
    dragged = null; schedulePreview();
  }

  function rerender() {
    if (!root) return;
    root.innerHTML = ctx ? dispatchSheetHtml(st, ctx) : sheetHtml(st);
    paint(); if (st.groups.length) refreshPreview();
  }
  function mount() {
    if (root) close();
    const s = doc.getElementById("aps-style");
    if (!s) { const el = doc.createElement("style"); el.id = "aps-style"; el.textContent = CSS; doc.head.appendChild(el); }
    root = doc.createElement("div"); root.className = "aps-root";
    root.addEventListener("click", onClick); root.addEventListener("change", onChange);
    root.addEventListener("dragstart", onDragStart); root.addEventListener("dragover", onDragOver); root.addEventListener("drop", onDrop);
    doc.addEventListener("keydown", onKey, true);
    doc.body.appendChild(root);
  }

  async function projectNames() {
    try { const r = await fetchFn("/api/projects"); const j = await r.json(); return Object.fromEntries((j.projects || []).map((p) => [p.repo, p.name])); }
    catch (_) { return {}; }
  }

  /** Plan → "Run overnight": every project, all ready sprints, defaults. */
  async function open() {
    const defaults = await loadDefaults(fetchFn);
    st = { ...defaults, groups: [], preview: null, pending: false };
    ctx = null; mount(); root.innerHTML = sheetHtml(st);
    const names = await projectNames();
    const repos = Object.keys(names);
    try {
      const resp = await api(fetchFn, "/api/autopilot/preview", { projects: repos.map((p) => ({ project: p, sprints: "all_ready" })), policy: buildPolicy(st) }, false);
      if (!st) return root;
      st.preview = resp; st.groups = groupsFromPreview(resp, names);
    } catch (e) { if (st) setErr(e.message); }
    rerender();
    return root;
  }

  async function loadDispatchQueue() {
    const names = await projectNames();
    const resp = await api(fetchFn, "/api/autopilot/preview", { projects: [{ project: ctx.repo, sprints: "all_ready" }], policy: buildPolicy(st) }, false);
    if (!st) return;
    st.preview = resp; st.groups = groupsFromPreview(resp, names);
    const g = st.groups[0];
    if (g) { const i = g.rows.findIndex((r) => r.label === ctx.label); if (i > 0) g.rows.unshift(g.rows.splice(i, 1)[0]); }
  }

  /** Desktop dispatch sheet for one sprint; Autopilot checkbox always starts unchecked. */
  async function openDispatch(label, repo) {
    const defaults = await loadDefaults(fetchFn);
    st = { ...defaults, groups: [], preview: null, pending: false, autopilot: false };
    ctx = { label, repo }; mount(); root.innerHTML = dispatchSheetHtml(st, ctx); paint();
    return root;
  }

  return { open, openDispatch, close, start, state: () => st, root: () => root };
}

/** Move `from` to `to`'s position inside a group (running row stays first). */
export function moveRow(g, from, to) {
  const i = g.rows.findIndex((r) => r.label === from), j = g.rows.findIndex((r) => r.label === to);
  if (i < 0 || j < 0 || i === j || g.rows[i].readiness === "running_joins_first") return;
  const lock = g.rows[0].readiness === "running_joins_first" ? 1 : 0;
  g.rows.splice(Math.max(lock, j), 0, g.rows.splice(i, 1)[0]);
}

let _sheet = null;
export function smgmtOpenRunOvernight() {
  _sheet = _sheet || createAutopilotSheet();
  return _sheet.open();
}
export function smgmtOpenDispatchSheet(label) {
  const repo = typeof globalThis._smgmtRepo === "function" ? globalThis._smgmtRepo() || "" : "";
  _sheet = _sheet || createAutopilotSheet();
  return _sheet.openDispatch(label, repo);
}
