/* Autopilot night page (issue #3029).
 * Design refs: docs/design/commander-ui-revamp/AP-Night.html — ap.report, ap.signoff,
 * ap.parked, ap.timeline, ap.repairs. Data: GET /api/autopilot/{latest|id} plus
 * /actions; polled in place while the run is live.
 */
const TOKEN_KEY = "commander_api_token";
const _esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const COLORS = ["#3B82F6", "#8B5CF6", "#F59E0B", "#10B981", "#EC4899", "#06B6D4"];
const LEVELS = {
  infra: ["Infra", "#F4F4F5", "#3F3F46"], gate: ["Gate", "#F4F4F5", "#3F3F46"],
  quarantine: ["Quarantine", "#E0E7FF", "#3730A3"], revert: ["Revert", "#FEE2E2", "#991B1B"],
  retry: ["Retry", "#FEF3C7", "#92400E"], fixer: ["Fixer", "#DCFCE7", "#166534"],
  park: ["Park", "#FEF3C7", "#92400E"], rebase: ["Rebase", "#F4F4F5", "#3F3F46"],
};
export const REPAIR_LIMIT = 7;
const slug = (p) => String(p || "").split("/").pop();
const num = (l) => (/(\d+(?:\.\d+)?)$/.exec(l || "") || [, l || ""])[1];

export function hhmm(iso) {
  const d = new Date(iso);
  if (!iso || Number.isNaN(d.getTime())) return "";
  return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
}
const isLive = (run) => !!run && (run.status === "running" || run.status === "paused" || run.status === "stopping");

export function stopReason(run) {
  if (run.status === "stopped") return "stopped by you";
  const q = (run.queues || []).find((x) => x.stop_reason);
  if (!q) return "every queue empty";
  if (q.stop_reason === "stop_at") return "stop time";
  if (q.stop_reason === "usage_pause") return "usage " + (((run.policy || {}).usage_pause_pct) || 90) + "%";
  return "queue stopped: " + q.stop_reason;
}

export function headerTitle(run) {
  if (isLive(run)) return "Running · until " + (hhmm(run.stop_at) || "stop time");
  return "Finished " + (hhmm(run.finished_at) || "") + " · " + stopReason(run);
}

export function figures(run) {
  const sprints = (run.queues || []).flatMap((q) => q.sprints || []);
  const merged = sprints.filter((s) => s.state === "done");
  const parked = parkedRows(run);
  const ticketsTotal = sprints.reduce((n, s) => n + (s.tickets || []).length, 0);
  const ticketsMerged = sprints.reduce((n, s) => n + (s.merged || []).length, 0);
  const a = new Date(run.started_at), b = run.finished_at ? new Date(run.finished_at) : new Date();
  const mins = Number.isNaN(a.getTime()) ? 0 : Math.max(0, Math.floor((b - a) / 60000));
  const usage = Object.entries(run.usage || {}).map(([k, v]) => k + " " + v).join(" · ");
  return {
    sprintsMerged: merged.length, sprintsTotal: sprints.length, ticketsMerged, ticketsTotal,
    parked: parked.length, repairs: (run.actions || []).length || run.repairs_count || 0,
    duration: Math.floor(mins / 60) + "h " + (mins % 60) + "m", usage,
  };
}

export function summaryText(run) {
  const f = figures(run);
  const live = isLive(run);
  return `<b>${f.sprintsMerged} of ${f.sprintsTotal} sprints ${live ? "merged so far" : "merged into develop"}.</b> ` +
    `${f.ticketsMerged} of ${f.ticketsTotal} tickets made it in. ` +
    `${f.parked} ticket${f.parked === 1 ? " is" : "s are"} parked and need${f.parked === 1 ? "s" : ""} you, ` +
    `and ${f.sprintsMerged} sprint${f.sprintsMerged === 1 ? " is" : "s are"} waiting for your UAT sign-off.`;
}

export function signoffRows(run) {
  return (run.queues || []).flatMap((q, i) => (q.sprints || [])
    .filter((s) => s.state === "done")
    .map((s) => ({ project: q.project, sprint: s.label, color: COLORS[i % COLORS.length],
      merged: (s.merged || []).length, total: (s.tickets || []).length, pr: s.pr || null,
      signed: !!s.signed_off })));
}

export function parkedRows(run) {
  const out = [];
  for (const q of run.queues || []) {
    for (const s of q.sprints || []) {
      const reason = s.detail || s.stop_reason || (s.needs_human && s.needs_human.length ? "needs a human" : "failed");
      if ((s.failed || []).length) {
        for (const t of s.failed) out.push({ project: q.project, sprint: s.label, ticket: t, reason, human: (s.needs_human || []).includes(t) });
      } else if (s.state === "parked") {
        out.push({ project: q.project, sprint: s.label, ticket: null, reason, human: true });
      }
    }
  }
  return out;
}

export function repairWhere(a) {
  return [slug(a.project), a.sprint ? num(a.sprint) : "", a.ticket ? "#" + a.ticket : ""].filter(Boolean).join(" · ");
}
export function repairWhat(a) {
  const d = a.detail || {};
  return d.text ? String(d.text) : "Autopilot " + (a.kind || "repair");
}

/** Sprint blocks per lane: positions as % of the run's time window. */
export function timelineLanes(run, now = new Date()) {
  const t0 = new Date(run.started_at).getTime();
  const end = run.finished_at ? new Date(run.finished_at).getTime() : now.getTime();
  const stop = run.stop_at ? new Date(run.stop_at).getTime() : 0;
  const t1 = Math.max(end, isLive(run) && stop > end ? stop : 0, t0 + 60000);
  const span = t1 - t0;
  const pct = (t) => Math.min(100, Math.max(0, ((t - t0) / span) * 100));
  const actions = run.actions || [];
  const lanes = (run.queues || []).map((q, qi) => {
    let cursor = t0;
    const blocks = [];
    for (const s of q.sprints || []) {
      if (s.state === "queued") continue;
      const fin = s.merged_at ? new Date(s.merged_at).getTime() : end;
      const to = Math.max(fin, cursor);
      const dots = actions.filter((a) => a.project === q.project && a.sprint === s.label);
      blocks.push({ label: s.label, left: pct(cursor), width: Math.max(pct(to) - pct(cursor), 4),
        merged: (s.merged || []).length, total: (s.tickets || []).length, state: s.state, dots });
      cursor = to;
    }
    return { project: q.project, color: COLORS[qi % COLORS.length], blocks };
  });
  const ticks = [];
  const first = new Date(t0); first.setMinutes(0, 0, 0);
  for (let t = first.getTime() + 3600000; t < t1; t += 3600000) ticks.push(hhmm(new Date(t).toISOString()));
  return { lanes, start: hhmm(run.started_at), ticks, end: hhmm(new Date(t1).toISOString()) };
}

const chip = (txt, bg, fg) => `<span class="chip" style="background:${bg};color:${fg}">${_esc(txt)}</span>`;
const CSS = `<style>
.apn .btn{font:500 13px Inter,system-ui,sans-serif;height:32px;padding:0 12px;border-radius:7px;border:1px solid var(--border);background:var(--surface);color:var(--text);display:inline-flex;align-items:center;gap:6px;cursor:pointer;text-decoration:none}
.apn .btn.sm{height:28px;padding:0 10px;font-size:12px}.apn .btn.pri{background:var(--text);color:var(--bg);border-color:var(--text)}
.apn .card{background:var(--surface);border:1px solid var(--border);border-radius:10px}
.apn .chip{font:500 11px Inter,sans-serif;padding:2px 8px;border-radius:999px;white-space:nowrap}
.apn .h{font-size:14px;font-weight:600;margin:0}.apn .row{display:flex;align-items:center;gap:10px;padding:10px 16px;border-top:1px solid var(--border)}
.apn .grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}
.apn .blk{position:absolute;top:6px;bottom:6px;border-radius:6px;color:#fff;font:600 11px Inter,sans-serif;padding:0 8px;display:flex;align-items:center;gap:6px;overflow:hidden;white-space:nowrap}
.apn th{font:600 11px Inter,sans-serif;color:var(--text-sub);text-align:left;padding:8px 12px;border-bottom:1px solid var(--border)}
.apn td{padding:9px 12px;border-bottom:1px solid var(--border);vertical-align:top}.apn .mono{font-family:ui-monospace,Menlo,monospace}
@media(max-width:800px){.apn .grid2{grid-template-columns:1fr}.apn .figs{grid-template-columns:repeat(2,minmax(0,1fr))!important}}
</style>`;

export function headerHtml(run) {
  const a = hhmm(run.started_at);
  return `<header data-ref="ap.report.header" style="display:flex;align-items:flex-end;gap:12px;flex-wrap:wrap">` +
    `<div><div style="font-size:12px;color:var(--text-sub)">Autopilot${a ? " · started " + _esc(a) : ""}</div>` +
    `<h1 style="margin:2px 0 0;font-size:22px">${_esc(headerTitle(run))}</h1></div>` +
    `<div style="margin-left:auto;display:flex;gap:8px"><button class="btn" type="button" data-act="copy">Copy report</button>` +
    `<button class="btn" type="button" data-act="again">Run overnight again</button></div></header>`;
}

export function reportHtml(run) {
  const f = figures(run);
  const fig = (v, l, c = "") => `<div><div style="font-size:24px;font-weight:700;${c ? "color:" + c : ""}">${_esc(v)}</div><div style="font-size:12px;color:var(--text-sub)">${_esc(l)}</div></div>`;
  return `<section data-ref="ap.report" class="card" style="padding:18px 20px;display:flex;flex-direction:column;gap:14px">` +
    `<p style="margin:0;font-size:16px;line-height:1.5">${summaryText(run)}</p>` +
    `<div class="figs" style="display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px">` +
    fig(`${f.sprintsMerged}/${f.sprintsTotal}`, "sprints merged") + fig(`${f.ticketsMerged}/${f.ticketsTotal}`, "tickets merged") +
    fig(f.parked, "parked · need you", f.parked ? "#B45309" : "") + fig(f.repairs, "automatic repairs", "#4338CA") +
    fig(f.duration, f.usage || "usage not recorded") + `</div></section>`;
}

export function signoffHtml(run) {
  const rows = signoffRows(run);
  return `<section data-ref="ap.signoff" class="card" style="overflow:hidden"><div style="padding:12px 16px;display:flex;align-items:center"><h2 class="h">Waiting for your UAT sign-off</h2>` +
    `<span class="chip" style="margin-left:8px;background:#DBEAFE;color:#1E40AF">${rows.length}</span></div>` +
    (rows.length ? rows.map((r) => `<div class="row" data-project="${_esc(r.project)}" data-sprint="${_esc(r.sprint)}">` +
      `<span style="width:8px;height:8px;border-radius:2px;background:${r.color}"></span><b>Sprint ${_esc(num(r.sprint))}</b>` +
      `<span style="color:var(--text-sub)">${r.merged}/${r.total}${r.pr ? " · PR " + _esc(r.pr) : ""}</span>` +
      `<div style="margin-left:auto;display:flex;gap:6px"><a class="btn sm" href="/project/${encodeURIComponent(slug(r.project))}" data-ref="ap.signoff.open">Open UAT</a>` +
      (r.signed ? chip("Signed off", "#DCFCE7", "#166534") : `<button class="btn sm pri" type="button" data-act="signoff">Sign off</button>`) +
      `</div></div>`).join("") : `<div class="row" style="color:var(--text-sub)">Nothing waiting yet.</div>`) + `</section>`;
}

export function parkedHtml(run) {
  const rows = parkedRows(run);
  return `<section data-ref="ap.parked" class="card" style="overflow:hidden"><div style="padding:12px 16px;display:flex;align-items:center"><h2 class="h">Parked · need you</h2>` +
    `<span class="chip" style="margin-left:8px;background:#FEF3C7;color:#92400E">${rows.length}</span></div>` +
    (rows.length ? rows.map((r) => `<div class="row" style="align-items:flex-start" data-project="${_esc(r.project)}" data-sprint="${_esc(r.sprint)}" data-ticket="${_esc(r.ticket)}">` +
      `<span class="mono" style="color:var(--text-sub)">${r.ticket ? "#" + _esc(r.ticket) : "sprint"}</span>` +
      `<div style="flex:1;min-width:0"><b>${r.ticket ? "Ticket #" + _esc(r.ticket) : "Sprint " + _esc(num(r.sprint))}</b>` +
      `<div style="font-size:12px;color:var(--text-sub);margin-top:2px">Sprint ${_esc(num(r.sprint))} · ${_esc(r.reason)}</div></div>` +
      (r.ticket && !r.human ? `<button class="btn sm" type="button" data-act="retry">Retry</button>`
        : `<a class="btn sm" href="/project/${encodeURIComponent(slug(r.project))}" data-ref="ap.parked.open">Open</a>`) + `</div>`).join("")
      : `<div class="row" style="color:var(--text-sub)">Nothing parked.</div>`) + `</section>`;
}

export function timelineHtml(run, now = new Date()) {
  const t = timelineLanes(run, now);
  return `<section data-ref="ap.timeline" class="card" style="padding:14px 18px"><div style="display:flex;align-items:center;margin-bottom:10px"><h2 class="h">The night</h2>` +
    `<span style="margin-left:10px;font-size:12px;color:var(--text-sub)">one lane per project · dots are repairs</span></div>` +
    `<div style="display:grid;grid-template-columns:100px minmax(0,1fr);gap:8px 12px;align-items:center"><span></span>` +
    `<div class="mono" style="display:flex;justify-content:space-between;font-size:11px;color:var(--text-sub)"><span>${_esc(t.start)}</span>${t.ticks.map((x) => `<span>${_esc(x)}</span>`).join("")}<span>${_esc(t.end)}</span></div>` +
    t.lanes.map((l) => `<b>${_esc(slug(l.project))}</b><div style="position:relative;height:38px;background:var(--surface-2);border-radius:8px">` +
      l.blocks.map((b) => `<div class="blk" data-ref="ap.timeline.block" data-sprint="${_esc(b.label)}" style="left:${b.left.toFixed(1)}%;width:${b.width.toFixed(1)}%;background:${l.color}">` +
        `${_esc(num(b.label))} · ${b.merged}/${b.total}` +
        b.dots.map((a) => `<span data-ref="ap.timeline.dot" title="${_esc(repairWhat(a))}" style="width:7px;height:7px;border-radius:50%;background:#E0E7FF;flex:none"></span>`).join("") + `</div>`).join("") +
      `</div>`).join("") + `</div></section>`;
}

export function repairsHtml(actions, showAll = false) {
  const list = actions || [];
  const shown = showAll ? list : list.slice(0, REPAIR_LIMIT);
  return `<section data-ref="ap.repairs" class="card" style="overflow:hidden"><div style="padding:12px 16px;display:flex;align-items:center"><h2 class="h">Automatic repairs</h2>` +
    `<span class="chip" style="margin-left:8px;background:#E0E7FF;color:#3730A3">${list.length}</span>` +
    `<span style="margin-left:auto;font-size:12px;color:var(--text-sub)">all committed on the sprint branch · undo reverses the change</span></div>` +
    `<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse"><thead><tr><th>Time</th><th>Where</th><th>Level</th><th>What happened</th><th>Evidence</th><th></th></tr></thead><tbody>` +
    (shown.length ? shown.map((a) => {
      const [name, bg, fg] = LEVELS[a.kind] || [a.kind || "Repair", "#F4F4F5", "#3F3F46"];
      const link = (a.evidence_links || [])[0];
      const href = link && typeof link === "object" ? (link.url || link.href) : link;
      const undone = !!a.undone_at;
      return `<tr data-id="${_esc(a.id)}"><td class="mono">${_esc(hhmm(a.created_at))}</td><td>${_esc(repairWhere(a))}</td>` +
        `<td>${chip(name, bg, fg)}</td><td>${_esc(repairWhat(a))}${undone ? " · undone" : ""}</td>` +
        `<td>${href ? `<a href="${_esc(href)}" target="_blank" rel="noopener" data-ref="ap.repairs.evidence">${_esc(a.kind === "quarantine" ? "proof run" : "log")}</a>` : ""}</td>` +
        `<td>${a.undoable && !undone ? `<button class="btn sm" type="button" data-act="undo" data-action-id="${_esc(a.id)}">Undo</button>` : ""}</td></tr>`;
    }).join("") : `<tr><td colspan="6" style="color:var(--text-sub)">No repairs.</td></tr>`) +
    `</tbody></table></div>` +
    (list.length > REPAIR_LIMIT ? `<div style="padding:10px 16px;font-size:12px;color:var(--text-sub);border-top:1px solid var(--border)">` +
      (showAll ? `Showing all ${list.length} · <a href="#" data-act="less">show fewer</a>`
        : `Showing ${REPAIR_LIMIT} of ${list.length} · <a href="#" data-act="more">show all</a>`) + `</div>` : "") + `</section>`;
}

export function emptyHtml() {
  return `<section data-ref="ap.empty" class="card" style="padding:28px;text-align:center"><p style="margin:0 0 14px;font-size:15px">No autopilot run yet.</p>` +
    `<button class="btn pri" type="button" data-act="again">Run overnight</button></section>`;
}

export function pageHtml(run, actions, opts = {}) {
  if (!run) return CSS + emptyHtml();
  const withActions = { ...run, actions };
  return CSS + headerHtml(withActions) + reportHtml(withActions) +
    `<div class="grid2">${signoffHtml(withActions)}${parkedHtml(withActions)}</div>` +
    timelineHtml(withActions, opts.now) + repairsHtml(actions, !!opts.showAll);
}

// ── DOM driver ──────────────────────────────────────────────────────────────
function _token() { try { return globalThis.localStorage.getItem(TOKEN_KEY) || ""; } catch (_) { return ""; } }

async function _post(f, url, body) {
  const headers = { "Content-Type": "application/json" };
  if (_token()) headers.Authorization = "Bearer " + _token();
  const r = await f(url, { method: "POST", headers, body: body ? JSON.stringify(body) : undefined });
  if (!r.ok) {
    let msg = "HTTP " + r.status;
    try { const j = await r.json(); if (j && j.detail) msg = String(j.detail); } catch (_) { /* keep */ }
    throw new Error(msg);
  }
  return r;
}

export function runIdFromPath(pathname) {
  const m = /^\/autopilot\/([^/]+)\/?$/.exec(pathname || "");
  return m ? decodeURIComponent(m[1]) : null;
}

export function mountNight(root, deps = {}) {
  const f = deps.fetch || ((...a) => globalThis.fetch(...a));
  const pathname = deps.pathname || (globalThis.location && globalThis.location.pathname) || "/autopilot";
  const id = runIdFromPath(pathname);
  const st = { run: null, actions: [], showAll: false, error: "", timer: null };
  const paint = () => {
    root.innerHTML = pageHtml(st.run, st.actions, { showAll: st.showAll }) +
      (st.error ? `<div role="alert" style="color:var(--red);font-size:12px;margin-top:10px">${_esc(st.error)}</div>` : "");
  };
  async function load() {
    try {
      const r = await f(id ? "/api/autopilot/" + encodeURIComponent(id) : "/api/autopilot/latest");
      if (!r.ok) throw new Error("HTTP " + r.status);
      st.run = (await r.json()) || null;
      if (st.run) {
        const a = await f("/api/autopilot/" + encodeURIComponent(st.run.autopilot_id) + "/actions?limit=500");
        if (a.ok) st.actions = (await a.json()).actions || [];
      }
      st.error = "";
    } catch (e) { st.error = "Could not load the night: " + e.message; }
    paint();
    if (st.run && isLive(st.run) && !st.timer) st.timer = setInterval(load, deps.pollMs || 10000);
    else if ((!st.run || !isLive(st.run)) && st.timer) { clearInterval(st.timer); st.timer = null; }
  }
  root.addEventListener("click", async (e) => {
    const t = e.target.closest && e.target.closest("[data-act]");
    if (!t) return;
    const act = t.getAttribute("data-act");
    const row = t.closest("[data-project]");
    if (act === "more" || act === "less") { e.preventDefault(); st.showAll = act === "more"; return paint(); }
    if (act === "again") { if (typeof globalThis.smgmtOpenRunOvernight === "function") globalThis.smgmtOpenRunOvernight(); return; }
    try {
      if (act === "copy") {
        const r = await f("/api/autopilot/" + encodeURIComponent(st.run.autopilot_id) + "/report");
        await globalThis.navigator.clipboard.writeText((await r.json()).markdown || "");
        t.textContent = "Copied"; return;
      }
      if (act === "signoff") {
        const confirmFn = deps.confirm || globalThis.confirm;
        const sprint = row.getAttribute("data-sprint"), project = row.getAttribute("data-project");
        let _pv = null;
        try { _pv = await (await f(`/api/sprints/${encodeURIComponent(sprint)}/uat-preview?project=${encodeURIComponent(project)}`)).json(); } catch (_) { _pv = null; }
        const _close = _pv && typeof _pv.count === "number" ? `Close ${_pv.count} ticket${_pv.count !== 1 ? "s" : ""}` : "Close its UAT tickets";
        const _move = _pv && _pv.move_count ? `, Move ${_pv.move_count} to backlog` : "";
        if (confirmFn && !confirmFn(`Sign off ${sprint}? ${_close}${_move}.`)) return;
        await _post(f, `/api/sprints/${encodeURIComponent(sprint)}/uat-signoff`, { project });
        for (const q of st.run.queues) for (const s of q.sprints) if (q.project === project && s.label === sprint) s.signed_off = true;
        return paint();
      }
      if (act === "retry") {
        await _post(f, `/api/sprints/${encodeURIComponent(row.getAttribute("data-sprint"))}/retry-child`,
          { project: row.getAttribute("data-project"), tickets: [Number(row.getAttribute("data-ticket"))] });
        return load();
      }
      if (act === "undo") {
        e.preventDefault();
        await _post(f, `/api/repairs/${encodeURIComponent(t.getAttribute("data-action-id"))}/undo`);
        return load();
      }
    } catch (err) { st.error = "Could not " + act + ": " + err.message; paint(); }
  });
  load();
  return { load, state: st, stop() { if (st.timer) clearInterval(st.timer); } };
}
