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

function actionHtml(a, rowId) {
  if (a.href) {
    return '<a class="ov-act" data-ref="overview.needs-attention.action" data-action="' + esc(a.type) +
      '" href="' + esc(a.href) + '">' + esc(a.label) + "</a>";
  }
  return '<button type="button" class="ov-act" data-ref="overview.needs-attention.action" data-action="' +
    esc(a.type) + '" data-row="' + esc(rowId) + '">' + esc(a.label) + "</button>";
}

export function rowHtml(row) {
  const what = row.ticket != null ? "#" + row.ticket + " " + (row.title || "") : (row.sprint || "");
  return '<li class="ov-row" data-ref="overview.needs-attention.row" data-kind="' + esc(row.kind) +
    '" data-id="' + esc(row.id) + '">' +
    '<a class="ov-row-link" href="' + esc(rowHref(row)) + '"><span class="ov-proj">' + esc(row.project) +
    '</span><span class="ov-what">' + esc(what) + '</span></a>' +
    '<span class="ov-actions">' + (row.actions || []).map((a) => actionHtml(a, row.id)).join("") + "</span>" +
    '<span class="ov-err" role="alert" hidden></span></li>';
}

export function listHtml(rows) {
  const groups = groupRows(rows);
  if (!groups.length) {
    return '<p class="ov-empty" data-ref="overview.needs-attention.empty">Nothing needs attention.</p>';
  }
  return groups.map((g) => '<h3 class="ov-group">' + esc(g.label) + "</h3><ul class=\"ov-list\">" +
    g.rows.map(rowHtml).join("") + "</ul>").join("");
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
    if (pct != null && pct >= 90) style = ' style="background:#FEE2E2;color:#991B1B;border-color:#FCA5A5"';
    else if (pct != null && pct >= 80) style = ' style="background:#FEF3C7;color:#92400E;border-color:#FCD34D"';
    const level = pct != null && pct >= 90 ? "red" : pct != null && pct >= 80 ? "amber" : "ok";
    const tip = total.toLocaleString() + " tokens" +
      (d.budget_tokens ? " of " + Number(d.budget_tokens).toLocaleString() : "") + (win ? " (" + win + ")" : "");
    return '<span class="ov-chip" data-ref="overview.usage-chip" data-provider="' + esc(n) +
      '" data-level="' + level + '" title="' + esc(tip) + '"' + style + ">" + esc(text) + "</span>";
  }).join("");
}

async function _json(url, init) {
  const r = await fetch(url, init);
  if (!r.ok) throw new Error(url + " → " + r.status);
  return r.json();
}

export async function loadAttention(root, fetcher) {
  const host = root.querySelector('[data-ref="overview.needs-attention"]');
  const data = await (fetcher || _json)("/api/overview/attention");
  host.innerHTML = listHtml(data.rows);
  return data;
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

export function mount(root) {
  const host = root.querySelector('[data-ref="overview.needs-attention"]');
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
  if (globalThis.commanderOverviewTable) globalThis.commanderOverviewTable.loadProjects(root);
  if (globalThis.commanderOverviewEnv) globalThis.commanderOverviewEnv.loadEnvironments(root);
  return loadAttention(root).catch((e) => {
    host.innerHTML = '<p class="ov-error" role="alert">Could not load: ' + esc(e.message) + "</p>";
  });
}
