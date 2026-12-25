/* Overview: "Sign off all · N sprints" (issue #3105; boards OV-Main ov.signoff-all, OV-SignoffAll ov.signoff-dialog).
 *
 * Finished sprints only: rows of kind uat_waiting (the server already drops running sprints, #3087).
 * Scope per sprint comes from the existing GET /api/sprints/{label}/uat-preview; each sign-off is the
 * existing POST /api/sprints/{label}/uat-signoff, which moves leftovers to the backlog. Sequential; one
 * failure never stops the rest. No new server endpoint, no extra GitHub work on page load.
 */

const TOKEN_KEY = "commander_api_token";
const PROJECT_COLORS = { commander: "#3B82F6", "perf-coach": "#8B5CF6", lookout: "#0D9488", "viral-radar": "#F97316" };

function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
const plural = (n, one, many) => n + " " + (n === 1 ? one : many);
const sprintName = (label) => { const m = /^sprint-(\d+)/.exec(label || ""); return m ? "Sprint " + m[1] : label || ""; };

/** Finished sprints waiting for sign-off, from one attention snapshot. */
export function finishedRows(snapshot) {
  const rows = (snapshot && snapshot.rows) || [];
  const running = new Set(((snapshot && snapshot.running_sprints) || []).map((r) => r.repo + "|" + r.sprint));
  return rows.filter((r) => r.kind === "uat_waiting" && !running.has(r.repo + "|" + r.sprint));
}

export function buttonLabel(n) { return "Sign off all · " + plural(n, "sprint", "sprints"); }

/** Running sprints shown as "Not included, still running". */
export function runningLine(snapshot, nameOf) {
  const list = ((snapshot && snapshot.running_sprints) || []);
  if (!list.length) return "";
  const names = list.map((r) => ((nameOf && nameOf(r.repo)) || String(r.repo || "").split("/").pop()) + " " +
    String(r.sprint || "").replace(/^sprint-/, ""));
  return "Not included, still running: " + names.join(", ");
}

/** Totals follow the ticks. */
export function totals(items, ticked) {
  let close = 0, left = 0, n = 0;
  items.forEach((it, i) => {
    if (!ticked[i]) return;
    n += 1; close += it.close || 0; left += (it.leftover || []).length;
  });
  return { sprints: n, close, leftover: left };
}

function headline(t) { return "Sign off " + plural(t.sprints, "sprint", "sprints") + "?"; }
function submitLabel(t) { return t.sprints ? "Sign off " + plural(t.sprints, "sprint", "sprints") : "Sign off"; }

function projectChip(it) {
  const slug = String(it.repo || "").split("/").pop();
  const color = PROJECT_COLORS[slug] || "#64748B";
  return '<span class="soa-chip" data-ref="ov.signoff-dialog.project" style="color:' + color + '"><i style="background:' + color +
    '"></i>' + esc(it.project || slug) + "</span>";
}

export function itemDetail(it) {
  if (it.error) return '<span class="soa-err">' + esc(it.error) + "</span>";
  if (it.loading) return '<span class="soa-dim">Loading…</span>';
  const left = (it.leftover || []).map((n) => "#" + n).join(", ");
  return esc(plural(it.close || 0, "ticket closes", "tickets close")) +
    (left ? ' <span class="soa-left">' + esc(left) + " goes to the backlog</span>" : "");
}

export function dialogHtml(items, ticked, runLine, phase) {
  const t = totals(items, ticked);
  const running = phase === "running";
  const rows = items.map((it, i) => {
    const st = it.status || "";
    let right;
    if (st === "progress") right = '<span class="soa-dim" data-ref="ov.signoff-dialog.status" data-state="progress">Signing off…</span>';
    else if (st === "done") right = '<span class="soa-ok" data-ref="ov.signoff-dialog.status" data-state="done">Signed off</span>';
    else if (st === "failed" || st === "skipped") {
      right = '<span class="soa-err" data-ref="ov.signoff-dialog.status" data-state="' + st + '">' + esc(it.reason || "Failed") + "</span>" +
        (st === "failed" && !running ? ' <button type="button" class="soa-btn" data-act="retry" data-i="' + i + '">Retry</button>' : "");
    } else right = itemDetail(it);
    const box = '<input type="checkbox" data-i="' + i + '" aria-label="Include ' + esc(sprintName(it.sprint)) + '"' +
      (ticked[i] ? " checked" : "") + (phase ? " disabled" : "") + ">";
    return '<li class="soa-row" data-ref="ov.signoff-dialog.row" data-i="' + i + '">' + box + projectChip(it) +
      '<b class="soa-name">' + esc(sprintName(it.sprint)) + '</b><span class="soa-right">' + right + "</span></li>";
  }).join("");
  const sub = phase ? "" : esc(plural(t.close, "ticket", "tickets")) + " will be closed as approved. Untick any sprint you haven't tested on UAT.";
  const finished = phase === "done";
  return '<div class="soa-scrim" data-act="cancel"></div>' +
    '<section class="soa-dlg" role="dialog" aria-modal="true" aria-label="Sign off sprints" data-ref="ov.signoff-dialog">' +
    '<h2 class="soa-h">' + (phase ? "Signing off sprints" : esc(headline(t))) + "</h2>" +
    '<p class="soa-sub">' + sub + "</p>" +
    '<ul class="soa-list">' + rows + "</ul>" +
    (runLine ? '<p class="soa-run" data-ref="ov.signoff-dialog.running">' + esc(runLine) + "</p>" : "") +
    '<div class="soa-foot"><button type="button" class="soa-btn" data-act="cancel">' + (finished ? "Close" : "Cancel") + "</button>" +
    (finished ? "" : '<button type="button" class="soa-btn soa-pri" data-act="go" data-ref="ov.signoff-dialog.submit"' +
      (t.sprints && !running ? "" : " disabled") + ">" + esc(submitLabel(t)) + "</button>") + "</div></section>";
}

export const CSS =
  ".soa-root{position:fixed;inset:0;z-index:2000;display:flex;align-items:center;justify-content:center;font:14px/1.4 Inter,system-ui,sans-serif}" +
  ".soa-scrim{position:absolute;inset:0;background:rgba(0,0,0,.45)}" +
  ".soa-dlg{position:relative;width:min(664px,calc(100vw - 32px));max-height:calc(100vh - 48px);overflow:auto;background:var(--surface,#fff);color:var(--text,#18181b);border-radius:16px;padding:22px;box-shadow:0 20px 60px rgba(0,0,0,.3);box-sizing:border-box}" +
  ".soa-h{margin:0;font-size:18px}.soa-sub{margin:4px 0 12px;font-size:13px;color:var(--text-sub,#52525b)}" +
  ".soa-list{list-style:none;margin:0;padding:0;border:1px solid var(--border,#e4e4e7);border-radius:10px}" +
  ".soa-row{display:flex;align-items:center;gap:12px;padding:10px 12px;border-top:1px solid var(--border,#e4e4e7)}.soa-row:first-child{border-top:0}" +
  ".soa-chip{display:inline-flex;align-items:center;gap:6px;font-size:11px;font-weight:600;padding:2px 8px;border-radius:10px;background:var(--surface-2,#f4f4f5);white-space:nowrap}" +
  ".soa-chip i{width:10px;height:10px;border-radius:3px;display:inline-block}" +
  ".soa-name{white-space:nowrap}.soa-right{margin-left:auto;text-align:right;font-size:13px}" +
  ".soa-left{color:#92400E;margin-left:8px}.soa-dim{color:var(--text-sub,#52525b)}.soa-ok{color:var(--green,#15803d);font-weight:600}.soa-err{color:var(--red,#b91c1c)}" +
  ".soa-run{margin:12px 0 0;padding:8px 12px;border-radius:8px;background:var(--surface-2,#f4f4f5);font-size:13px}" +
  ".soa-foot{display:flex;justify-content:flex-end;gap:8px;margin-top:16px}" +
  ".soa-btn{font:inherit;font-size:13px;padding:6px 14px;border:1px solid var(--border,#d4d4d8);border-radius:8px;background:var(--surface,#fff);color:var(--text,#18181b);cursor:pointer}" +
  ".soa-pri{background:var(--text,#18181b);color:var(--bg,#fff);border-color:var(--text,#18181b)}.soa-btn:disabled{opacity:.45;cursor:not-allowed}" +
  ".soa-all{font:inherit;font-size:13px;font-weight:600;padding:7px 14px;border-radius:8px;border:1px solid var(--text,#18181b);background:var(--text,#18181b);color:var(--bg,#fff);cursor:pointer}";

function authHeaders(win) {
  const h = { "Content-Type": "application/json" };
  try {
    const t = (win.commanderMobileToken && win.commanderMobileToken.getToken && win.commanderMobileToken.getToken()) ||
      (win.localStorage && win.localStorage.getItem(TOKEN_KEY)) || "";
    if (t) h.Authorization = "Bearer " + t;
  } catch (_) { /* no storage */ }
  return h;
}

const enc = encodeURIComponent;

/** Sign off one sprint. Returns {ok, reason}. A sprint that started running since the dialog opened is skipped. */
export async function signOffOne(it, deps) {
  const fresh = await deps.snapshot().catch(() => null);
  if (fresh && (fresh.running_sprints || []).some((r) => r.repo === it.repo && r.sprint === it.sprint)) {
    return { ok: false, skipped: true, reason: "Started running after this dialog opened, skipped" };
  }
  let r;
  try {
    r = await deps.fetch("/api/sprints/" + enc(it.sprint) + "/uat-signoff", {
      method: "POST", headers: authHeaders(deps.win || globalThis), body: JSON.stringify({ project: it.repo }) });
  } catch (e) { return { ok: false, reason: (e && e.message) || "Request failed" }; }
  let body = null;
  try { body = await r.json(); } catch (_) { /* non-JSON */ }
  if (!r.ok) {
    const d = body && (body.detail || body.error);
    return { ok: false, reason: typeof d === "string" ? d : "HTTP " + r.status };
  }
  if (body && body.errors && body.errors.length) {
    return { ok: false, reason: body.errors.map((e) => (e.number ? "#" + e.number + ": " : "") + e.error).join("; ") };
  }
  return { ok: true };
}

/** Sequential batch; one failure never stops the rest. onUpdate(i) after each state change. */
export async function runBatch(items, indexes, deps, onUpdate) {
  let tokenStop = "";
  for (const i of indexes) {
    const it = items[i];
    if (tokenStop) { it.status = "failed"; it.reason = tokenStop; onUpdate(i); continue; }
    it.status = "progress"; it.reason = ""; onUpdate(i);
    const res = await signOffOne(it, deps);
    // Token dialog cancelled: do not ask again for every remaining sprint.
    if (!res.ok && /API token required/i.test(res.reason || "")) tokenStop = res.reason;
    it.status = res.ok ? "done" : res.skipped ? "skipped" : "failed";
    it.reason = res.reason || "";
    onUpdate(i);
  }
}

/** Open the confirm. deps: {fetch, doc, win, snapshot(), refresh()}. Returns {close, items, ready}. */
export function openDialog(snapshot, deps) {
  const doc = deps.doc || document;
  const rows = finishedRows(snapshot);
  const items = rows.map((r) => ({ repo: r.repo, project: r.project, sprint: r.sprint, close: 0, leftover: [], loading: true }));
  const ticked = items.map(() => true);
  const runLine = runningLine(snapshot, (repo) => (rows.find((r) => r.repo === repo) || {}).project);
  if (!doc.getElementById("soa-style")) {
    const s = doc.createElement("style"); s.id = "soa-style"; s.textContent = CSS; doc.head.appendChild(s);
  }
  const root = doc.createElement("div");
  root.className = "soa-root";
  doc.body.appendChild(root);
  let phase = "";
  const render = () => { root.innerHTML = dialogHtml(items, ticked, runLine, phase); };
  const close = () => { root.remove(); if (phase) deps.refresh && deps.refresh(); };
  const ready = Promise.all(items.map(async (it) => {
    try {
      const r = await deps.fetch("/api/sprints/" + enc(it.sprint) + "/uat-preview?project=" + enc(it.repo));
      if (!r.ok) throw new Error("HTTP " + r.status);
      const p = await r.json();
      it.close = p.count || 0;
      it.leftover = (p.move_to_backlog || []).map((m) => m.number);
    } catch (e) { it.error = "Could not load preview: " + ((e && e.message) || e); }
    it.loading = false;
  })).then(render);
  render();

  async function go(indexes) {
    phase = "running"; render();
    await runBatch(items, indexes, { fetch: deps.fetch, win: deps.win, snapshot: deps.snapshot }, render);
    phase = "done"; render();
  }
  root.addEventListener("change", (ev) => {
    const i = ev.target && ev.target.getAttribute && ev.target.getAttribute("data-i");
    if (i == null || ev.target.type !== "checkbox") return;
    ticked[+i] = ev.target.checked; render();
  });
  root.addEventListener("click", (ev) => {
    const el = ev.target.closest && ev.target.closest("[data-act]");
    if (!el || el.disabled) return;
    const act = el.getAttribute("data-act");
    if (act === "cancel") { if (phase !== "running") close(); } else if (act === "go") {
      // Sprints whose preview failed are never signed off blind.
      go(items.map((_, i) => i).filter((i) => ticked[i] && !items[i].error && !items[i].loading));
    } else if (act === "retry") go([+el.getAttribute("data-i")]);
  });
  return { close, items, ticked, ready, root };
}

/** Show/hide the header button for one snapshot. Needs 2+ finished sprints. */
export function renderButton(host, snapshot, onClick) {
  if (!host) return;
  const n = finishedRows(snapshot).length;
  if (n < 2) { host.innerHTML = ""; host.hidden = true; return; }
  host.hidden = false;
  host.innerHTML = '<button type="button" class="soa-all" data-ref="ov.signoff-all">' + esc(buttonLabel(n)) + "</button>";
  host.querySelector("button").onclick = onClick;
}
