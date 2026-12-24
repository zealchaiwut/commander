/* Overview page: cross-project "Needs attention" list (issue #2494).
 *
 * Pure helpers (exported for node --test) plus thin DOM glue. Rows come from
 * GET /api/overview/attention; nothing here hardcodes names or numbers.
 */

export const KIND_ORDER = ["failed", "ready_to_merge", "uat_waiting", "not_ready"];
export const KIND_LABEL = {
  failed: "Failed",
  ready_to_merge: "Ready to merge",
  uat_waiting: "UAT waiting",
  not_ready: "Not ready",
};

export function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

/** Stable order: category, then project, then sprint, then ticket. */
export function orderRows(rows) {
  const rank = (k) => { const i = KIND_ORDER.indexOf(k); return i < 0 ? KIND_ORDER.length : i; };
  return (Array.isArray(rows) ? rows : []).slice().sort((a, b) =>
    rank(a.kind) - rank(b.kind) ||
    String(a.project).localeCompare(String(b.project)) ||
    String(a.sprint || "").localeCompare(String(b.sprint || ""), undefined, { numeric: true }) ||
    (a.ticket || 0) - (b.ticket || 0));
}

/** Group ordered rows by category, dropping empty categories. */
export function groupRows(rows) {
  const ordered = orderRows(rows);
  return KIND_ORDER.map((kind) => ({ kind, label: KIND_LABEL[kind], rows: ordered.filter((r) => r.kind === kind) }))
    .filter((g) => g.rows.length);
}

/** Row route: the row's own project-scoped href. */
export function rowHref(row) {
  return (row && row.href) || "#";
}

export const TYPE_LABEL = { failed: "Failed", merge: "Merge", uat: "UAT", not_ready: "Not ready", parked: "Parked" };
const KIND_TO_TYPE = { failed: "failed", ready_to_merge: "merge", uat_waiting: "uat", not_ready: "not_ready" };
const TYPE_COLOR = {
  failed: "background:var(--red-bg);color:var(--red)",
  merge: "background:var(--green-bg);color:var(--green)",
  uat: "background:var(--blue-bg);color:var(--blue)",
  not_ready: "background:var(--amber-bg);color:var(--amber)",
  parked: "background:var(--amber-bg);color:var(--amber)",
};

export function rowType(row) {
  return row.type || KIND_TO_TYPE[row.kind] || "not_ready";
}

/** "12m ago" style age; empty string when the timestamp is missing/invalid. */
export function ageText(ts, now) {
  const t = Date.parse(ts || "");
  if (isNaN(t)) return "";
  const s = Math.max(0, Math.floor(((now == null ? Date.now() : now) - t) / 1000));
  if (s < 60) return "just now";
  if (s < 3600) return Math.floor(s / 60) + "m ago";
  if (s < 86400) return Math.floor(s / 3600) + "h ago";
  return Math.floor(s / 86400) + "d ago";
}

/** "Commander, Sprint 1031, 12m ago" muted line. */
/** Not-ready drafts read "draft for 22 days" rather than "22d ago". */
export function draftText(ts, now) {
  const t = Date.parse(ts || "");
  if (isNaN(t)) return "";
  const d = Math.max(0, Math.floor(((now == null ? Date.now() : now) - t) / 86400000));
  return d < 1 ? "draft for less than a day" : "draft for " + d + (d === 1 ? " day" : " days");
}

export function metaText(row, now) {
  const m = /^sprint-(\d+)/.exec(row.sprint || "");
  const age = rowType(row) === "not_ready" ? draftText(row.created_at, now) : ageText(row.created_at, now);
  return [row.project, m ? "Sprint " + m[1] : row.sprint, age]
    .filter(Boolean).join(", ");
}

export function summaryText(summary) {
  const s = summary || {};
  const n = (v) => Number(v) || 0;
  return n(s.projects) + " projects, " + n(s.running) + " running, " + n(s.attention) + " need attention";
}

function actionHtml(a, rowId, primary) {
  const cls = "ov-act " + (primary ? "ov-act-primary" : "ov-act-ghost");
  if (a.href) {
    return '<a class="' + cls + '" data-ref="overview.needs-attention.action" data-action="' + esc(a.type) +
      '" href="' + esc(a.href) + '">' + esc(a.label) + "</a>";
  }
  return '<button type="button" class="' + cls + '" data-ref="overview.needs-attention.action" data-action="' +
    esc(a.type) + '" data-row="' + esc(rowId) + '">' + esc(a.label) + "</button>";
}

export function rowHtml(row, now) {
  const type = rowType(row);
  const sm = row.ticket == null ? /^sprint-(\d+)/.exec(row.sprint || "") : null;
  const what = row.ticket != null ? "#" + row.ticket + " " + (row.title || "") : (sm ? "Sprint " + sm[1] : row.sprint || "");
  const reason = String(row.reason || "").replace(/^Not ready: /, "");
  const title = reason ? what + (row.ticket != null ? " — " : " · ") + reason : what;
  const acts = row.actions || [];
  return '<li class="ov-row" data-ref="overview.needs-attention.row" data-kind="' + esc(row.kind) +
    '" data-type="' + esc(type) + '" data-id="' + esc(row.id) + '">' +
    '<span class="ov-pill" data-ref="overview.needs-attention.pill" style="' + TYPE_COLOR[type] + '">' +
    esc(TYPE_LABEL[type]) + "</span>" +
    '<a class="ov-row-link" href="' + esc(rowHref(row)) + '"><span class="ov-what">' + esc(title) +
    '</span><span class="ov-meta">' + esc(metaText(row, now)) + "</span></a>" +
    '<span class="ov-actions">' + acts.map((a, i) => actionHtml(a, row.id, i === acts.length - 1)).join("") + "</span>" +
    '<span class="ov-err" role="alert" hidden></span></li>';
}

/** One line per project: last run status, finished time, passed/failed counts (#2862). */
export function lastRunLine(r) {
  const head = r.project + (r.sprint != null ? " sprint " + r.sprint : "");
  const status = r.run_status || r.status;
  if (r.passed == null && r.failed == null && !r.finished_at) {
    return head + (status ? " " + status : " — no runs yet");
  }
  const when = r.finished_at ? new Date(r.finished_at) : null;
  const t = when && !isNaN(when.getTime()) ? " · finished " + when.toISOString().slice(0, 16).replace("T", " ") : "";
  return head + (status ? " " + status : "") + t + " · " + (r.passed || 0) + " passed, " + (r.failed || 0) + " failed";
}

/** "1 skipped: Perf Coach Sprint 197 · Show" line + the revealed "Bring back" list (#3106). */
export function skippedHtml(skipped, open) {
  const list = Array.isArray(skipped) ? skipped : [];
  if (!list.length) return "";
  const name = (k) => { const m = /^sprint-(\d+)/.exec(k.sprint || ""); return (k.project || "") + " " + (m ? "Sprint " + m[1] : k.sprint || ""); };
  const head = list.length === 1 ? "1 skipped: " + name(list[0]) : list.length + " skipped";
  let html = '<div class="ov-skipped" data-ref="ov.skipped"><span>' + esc(head) + " · </span>" +
    '<button type="button" class="ov-link" data-action="skipped-toggle" aria-expanded="' + (open ? "true" : "false") + '">' +
    (open ? "Hide" : "Show") + "</button>";
  if (open) {
    html += '<ul class="ov-skipped-list">' + list.map((k) =>
      "<li>" + esc(name(k)) + ' <button type="button" class="ov-act" data-action="unskip" data-repo="' + esc(k.repo) +
      '" data-sprint="' + esc(k.sprint) + '">Bring back</button></li>').join("") + "</ul>";
  }
  return html + "</div>";
}

export function listHtml(rows, lastResults, now) {
  const ordered = orderRows(rows);
  if (!ordered.length) {
    const last = (lastResults || []).filter((r) => r && r.project).map(lastRunLine);
    return '<p class="ov-empty" data-ref="overview.needs-attention.empty">Nothing needs attention' +
      (last.length ? " — last run: " + esc(last.join("; ")) : "") + "</p>";
  }
  return '<ul class="ov-list">' + ordered.map((r) => rowHtml(r, now)).join("") + "</ul>";
}

function fmtTokens(n) {
  if (n >= 1e6) return (n / 1e6).toFixed(1).replace(/\.0$/, "") + "M";
  if (n >= 1e3) return (n / 1e3).toFixed(1).replace(/\.0$/, "") + "K";
  return String(n);
}

/** Chips for GET /api/usage/summary providers; empty state when none.
 *  `Subscription 41% · 5h` / `ICA 1.2M · 62% today`; amber >= 80%, red >= 90%. */
export function usageChipsHtml(summary) {
  const prov = (summary && summary.providers) || {};
  const names = Object.keys(prov);
  if (!names.length) return '<span class="ov-chip-empty" data-ref="overview.usage-empty">No usage data</span>';
  return names.map((n) => {
    const d = prov[n] || {};
    const total = Number(d.total || 0);
    const pct = d.pct != null ? Math.round(d.pct) : null;
    const win = d.window || "";
    const isIca = n === "ica";
    const label = isIca ? "ICA" : n === "subscription" ? "Subscription" : n;
    let text = label;
    if (isIca) {
      text += " " + fmtTokens(total);
      if (pct != null) text += " · " + pct + "%";
      if (win) text += " " + win;
    } else {
      if (pct != null) text += " " + pct + "%";
      if (win) text += " · " + win;
    }
    let style = "";
    if (pct != null && pct >= 90) style = ' style="background:var(--red-bg);color:var(--red);border-color:var(--red)"';
    else if (pct != null && pct >= 80) style = ' style="background:var(--amber-bg);color:var(--amber);border-color:var(--amber)"';
    const level = pct != null && pct >= 90 ? "red" : pct != null && pct >= 80 ? "amber" : "ok";
    const what = isIca ? "ICA gateway token usage today" : "Claude subscription usage in the rolling 5-hour window";
    const tip = what + ": " + total.toLocaleString() + " tokens" +
      (d.budget_tokens ? " of " + Number(d.budget_tokens).toLocaleString() : "") + (win ? " (" + win + ")" : "");
    return '<span class="ov-chip" data-ref="overview.usage-chip" data-provider="' + esc(n) +
      '" data-level="' + level + '" title="' + esc(tip) + '"' + style + ">" + esc(text) + "</span>";
  }).join("");
}

import { renderButton as _signoffButton, openDialog as _signoffDialog } from "./signoff-all.js";
import { createSection, setCountPending, setCount, shimmerListHtml } from "../shared/loading.js";

async function _json(url, init) {
  const r = await fetch(url, init);
  if (!r.ok) throw new Error(url + " → " + r.status);
  return r.json();
}

/** Rows to render for one snapshot: a sprint the sprint view reports as running
 *  is never listed as not ready (#2993). */
export function snapshotRows(snapshot) {
  const snap = snapshot || {};
  const running = new Set((snap.running_sprints || []).map((r) => (r.repo || "") + "|" + r.sprint));
  return orderRows(snap.rows).filter((r) =>
    !(r.kind === "not_ready" && (r.view_status === "running" || running.has((r.repo || "") + "|" + r.sprint))));
}

/** Render list and badge from ONE snapshot in one call. The list is always
 *  written before the badge so the badge never shows a number the list lacks. */
export function renderAttention(snapshot, sinks, now) {
  const snap = snapshot || {};
  const rows = snapshotRows(snap);
  sinks.list(listHtml(rows, snap.last_results, now) + skippedHtml(snap.skipped, snap.skippedOpen), rows);
  // The badge is the API's number (#2856); the server already applied the running-sprint rule.
  const apiCount = snap.needs_attention_count != null ? snap.needs_attention_count : snap.count;
  const total = apiCount != null ? apiCount : rows.length;
  if (sinks.summary) sinks.summary(summaryText({ ...(snap.summary || {}), attention: total }));
  sinks.badge(String(total));
  return rows;
}

let _skippedOpen = false;

function applyAttention(root, data) {
  data = { ...data, skippedOpen: _skippedOpen };
  const soa = root.querySelector('[data-ref="overview.signoff-all"]');
  if (soa) {
    _signoffButton(soa, data, () => _signoffDialog(data, {
      fetch: (u, i) => fetch(u, i), doc: root.ownerDocument || document, win: globalThis,
      snapshot: () => _json("/api/overview/attention"),
      refresh: () => loadAttention(root).catch(() => {}),
    }));
  }
  const host = root.querySelector('[data-ref="overview.needs-attention"]');
  const sum = root.querySelector('[data-ref="overview.summary"]');
  const cnt = root.querySelector('[data-ref="overview.needs-attention.count"]');
  renderAttention(data, {
    list: (html, rows) => { host.innerHTML = html; host._rows = rows; },
    summary: (t) => { if (sum) sum.textContent = t; },
    badge: (t) => { if (cnt) setCount(cnt, t); },
  });
}

export async function loadAttention(root, fetcher) {
  const data = await (fetcher || _json)("/api/overview/attention");
  applyAttention(root, data);
  return data;
}

/** First load goes through the shared section loader (shimmer, spinner words, Retry);
 *  later calls with {background:true} keep the rows on screen. */
export function attentionSection(root, fetcher) {
  const host = root.querySelector('[data-ref="overview.needs-attention"]');
  const cnt = root.querySelector('[data-ref="overview.needs-attention.count"]');
  const sec = createSection({
    host, statusEl: root.querySelector('[data-ref="overview.needs-attention.status"]'),
    label: "Loading what needs you…", noun: "what needs attention", shimmer: () => shimmerListHtml(4),
  });
  setCountPending(cnt);
  const reload = (o) => sec.load(({ signal }) => (fetcher || _json)("/api/overview/attention", { signal }),
    (data) => applyAttention(root, data), o);
  return { section: sec, load: reload };
}

/** "Autopilot running · 2 projects · ends ~02:30"; empty string when no run is active (#3030). */
export function autopilotChipText(ap) {
  if (!ap || !ap.active) return "";
  const d = new Date(ap.est_end || ap.stop_at || "");
  const t = isNaN(d.getTime()) ? "" : " · ends ~" + String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
  const n = Number(ap.project_count) || 0;
  return "Autopilot running · " + n + " project" + (n === 1 ? "" : "s") + t;
}

export async function loadAutopilotChip(root, fetcher) {
  const host = root.querySelector('[data-ref="overview.autopilot-chip"]');
  if (!host) return;
  let text = "";
  try { text = autopilotChipText((await (fetcher || _json)("/api/status")).autopilot); } catch (_) { /* hide chip */ }
  host.textContent = text;
  host.hidden = !text;
}

export async function loadUsage(root, fetcher) {
  const host = root.querySelector('[data-ref="overview.usage"]');
  if (!host) return;
  const get = fetcher || _json;
  try {
    // Each provider chip uses the window its budget is defined for.
    let budgets = {};
    try { budgets = (await get("/api/settings")).usage_budgets || {}; } catch (_) { /* default windows */ }
    const winOf = (k, dflt) => (budgets[k] && budgets[k].window) || dflt;
    const sw = winOf("subscription", "5h");
    const iw = winOf("ica", "today");
    const [sub, ica] = await Promise.all([
      get("/api/usage/summary?window=" + sw), get("/api/usage/summary?window=" + iw)]);
    host.innerHTML = usageChipsHtml({ providers: {
      subscription: sub.providers.subscription, ica: ica.providers.ica } });
  } catch (_) {
    host.innerHTML = usageChipsHtml(null);
  }
}

function undoToast(doc, message, onUndo) {
  let box = doc.getElementById("ov-toasts");
  if (!box) {
    box = doc.createElement("div");
    box.id = "ov-toasts";
    box.setAttribute("style", "position:fixed;bottom:16px;left:50%;transform:translateX(-50%);z-index:1000");
    doc.body.appendChild(box);
  }
  const t = doc.createElement("div");
  t.setAttribute("role", "status");
  t.setAttribute("style", "display:flex;gap:12px;align-items:center;background:var(--text);color:var(--bg);padding:8px 14px;border-radius:8px;font-size:13px");
  const m = doc.createElement("span"); m.textContent = message;
  const b = doc.createElement("button"); b.type = "button"; b.textContent = "Undo";
  b.setAttribute("data-action", "undo-skip");
  b.setAttribute("style", "font:inherit;background:none;border:0;color:inherit;text-decoration:underline;cursor:pointer");
  b.addEventListener("click", () => { t.remove(); onUndo(); });
  t.append(m, b); box.appendChild(t);
  setTimeout(() => t.remove(), 6000);
}

async function _post(url, body) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error((await r.text()) || "HTTP " + r.status);
}

export function mount(root) {
  const host = root.querySelector('[data-ref="overview.needs-attention"]');
  host.addEventListener("click", async (ev) => {
    const el = ev.target.closest && ev.target.closest("button[data-action]");
    if (!el) return;
    const act = el.getAttribute("data-action");
    if (act === "skipped-toggle") { _skippedOpen = !_skippedOpen; return loadAttention(root).catch(() => {}); }
    if (act === "unskip") {
      try { await _post("/api/overview/unskip", { project: el.getAttribute("data-repo"), sprint: el.getAttribute("data-sprint") }); }
      catch (_) { /* leave list as is */ }
      return loadAttention(root).catch(() => {});
    }
    if (act !== "skip") return;
    const li = el.closest("li");
    const err = li.querySelector(".ov-err");
    const row = (host._rows || []).find((r) => r.id === el.getAttribute("data-row"));
    if (!row) return;
    el.disabled = true;
    try {
      await _post("/api/overview/skip", { project: row.repo, sprint: row.sprint });
    } catch (e) {
      err.textContent = "Skip failed: " + (e && e.message ? e.message : e);
      err.hidden = false; el.disabled = false; return;
    }
    await loadAttention(root).catch(() => {});
    undoToast(root.ownerDocument || document, "Skipped " + row.sprint, async () => {
      try { await _post("/api/overview/unskip", { project: row.repo, sprint: row.sprint }); } catch (_) { /* ignore */ }
      loadAttention(root).catch(() => {});
    });
  });
  host.addEventListener("click", async (ev) => {
    const btn = ev.target.closest && ev.target.closest('button[data-action="retry"]');
    if (!btn) return;
    const li = btn.closest("li");
    const err = li.querySelector(".ov-err");
    const id = btn.getAttribute("data-row");
    const data = await _json("/api/overview/attention").catch(() => null);
    const row = data && data.rows.find((r) => r.id === id);
    const act = row && row.actions.find((a) => a.type === "retry");
    if (!act) { err.textContent = "Row is no longer available."; err.hidden = false; return; }
    btn.disabled = true;
    try {
      const r = await fetch(act.url, { method: act.method, headers: { "Content-Type": "application/json" },
        body: JSON.stringify(act.body) });
      if (!r.ok) throw new Error((await r.text()) || "HTTP " + r.status);
      await loadAttention(root);
    } catch (e) {
      err.textContent = "Retry failed: " + (e && e.message ? e.message : e);
      err.hidden = false;
      btn.disabled = false;
    }
  });
  loadUsage(root);
  loadAutopilotChip(root);
  if (globalThis.commanderOverviewTable) globalThis.commanderOverviewTable.loadProjects(root);
  if (globalThis.commanderOverviewEnv) globalThis.commanderOverviewEnv.loadEnvironments(root);
  return attentionSection(root).load();
}
