/* Overview page: environments table (issue #2496).
 *
 * Rows come from the existing GET /api/deploy/overview; per-env status from
 * GET /api/projects/{slug}/environments/{env}/run-state. No new endpoints.
 */
import { esc } from "./needs-attention.js";
import { swatchHtml } from "../shared/project-color.js";
import { createSection, shimmerTableHtml } from "../shared/loading.js";

export const EMPTY = "—";
export const COLUMNS = ["Env", "Branch", "Commit", "Status", "Port", "Drift"];
const ENV_ORDER = { prd: 0, uat: 1 };
const STATUS = {
  running: { label: "Running", bg: "var(--green-bg)", fg: "var(--green)" },
  stopped: { label: "Stopped", bg: "var(--red-bg)", fg: "var(--red)" },
  unknown: { label: "Unknown", title: "Status unknown: this environment is not hosted on this machine, so its run state cannot be checked.", bg: "var(--surface-2)", fg: "var(--text-muted)" },
};

export function statusKey(state) {
  return state === "running" ? "running" : state === "stopped" ? "stopped" : "unknown";
}

export function shortSha(sha) {
  return sha ? String(sha).slice(0, 8) : EMPTY;
}

/** Drift cell: {text, behind}. Non-numeric/negative → placeholder dash. */
export function driftInfo(n) {
  if (typeof n !== "number" || !Number.isFinite(n) || n < 0) return { text: EMPTY, behind: false };
  if (n === 0) return { text: "In sync", behind: false };
  return { text: n + " behind", behind: true };
}

export function rowHtml(card, state) {
  const k = statusKey(state);
  const s = STATUS[k];
  const d = driftInfo(card.commits_behind);
  const stale = card.drift_stale === true && typeof card.commits_behind === "number";
  const age = typeof card.drift_age_s === "number" ? " (checked " + Math.round(card.drift_age_s / 60) + " min ago)" : "";
  const tip = stale ? ' title="Drift is older than 5 minutes' + esc(age) + '"' : "";
  const driftCell = d.text === EMPTY ? esc(d.text)
    : '<span class="ov-chip" data-ref="overview.environments.drift"' + tip + ' style="' +
      (d.behind ? "background:var(--amber-bg);color:var(--amber)" : "background:var(--green-bg);color:var(--green)") + '">' + esc(d.text) + "</span>";
  return '<tr data-ref="overview.environments.row" data-project="' + esc(card.project) + '" data-env="' + esc(card.env) + '">' +
    '<td style="font-weight:600">' + esc(card.env) + "</td>" +
    '<td class="ovt-mono">' + esc(card.branch || EMPTY) + "</td>" +
    '<td class="ovt-mono">' + esc(k === "unknown" ? EMPTY : shortSha(card.git_sha)) + "</td>" +
    '<td><span class="ov-chip" data-status="' + k + '"' + (s.title ? ' title="' + esc(s.title) + '"' : "") + ' style="background:' + s.bg + ";color:" + s.fg + '">' + s.label + "</span></td>" +
    '<td class="ovt-mono">' + esc(card.port == null ? EMPTY : card.port) + "</td>" +
    "<td>" + driftCell + "</td></tr>";
}

export function sortCards(cards) {
  return cards.slice().sort((a, b) => String(a.project).localeCompare(String(b.project)) ||
    (ENV_ORDER[a.env] ?? 9) - (ENV_ORDER[b.env] ?? 9));
}

/** A row is a problem when it is behind develop or not running (Unknown is explained, not flagged). */
export function isProblem(card, state) {
  const k = statusKey(state);
  return k === "stopped" || driftInfo(card.commits_behind).behind;
}

/** One table, shared column widths; each project is a sub-heading row (name bold, repo mono). */
export function tableHtml(cards, states) {
  const rows = sortCards(Array.isArray(cards) ? cards : []);
  const st = states || {};
  if (!rows.length) return '<p class="ov-empty">No projects.</p>';
  let body = "";
  let last = null;
  rows.forEach((c) => {
    if (c.project !== last) {
      last = c.project;
      body += '<tr class="ovt-project" data-ref="overview.environments.group" data-project="' + esc(c.project) + '"><th colspan="' + COLUMNS.length +
        '" scope="colgroup" style="text-align:left">' + swatchHtml(c.color) + '<strong>' + esc(c.project) + "</strong>" +
        (c.repo ? ' <span class="ovt-mono">' + esc(c.repo) + "</span>" : "") + "</th></tr>";
    }
    body += rowHtml(c, st[c.project + "/" + c.env]);
  });
  return '<table class="ovt" style="table-layout:fixed;width:100%"><thead><tr>' + COLUMNS.map((c) => "<th>" + esc(c) + "</th>").join("") +
    "</tr></thead><tbody>" + body + "</tbody></table>" + manageLink(rows[0].project);
}

function manageLink(project) {
  return '<div style="padding:8px 10px"><a class="ov-manage-link" data-ref="overview.environments.manage" href="/project/' + encodeURIComponent(project) + '/deploy' +
    '" style="color:var(--text-sub);background:none;border:0;padding:0;text-decoration:none;font-size:inherit" onmouseover="this.style.textDecoration=\'underline\'" onmouseout="this.style.textDecoration=\'none\'">Manage in More › Deploy</a></div>';
}

async function defaultFetch(u, init) {
  const r = await fetch(u, init);
  if (!r.ok) throw new Error(u + " → " + r.status);
  return r.json();
}

/** Run-state per env; any failure for one env yields "unknown" without affecting the rest. */
export async function loadStates(cards, f) {
  const states = {};
  await Promise.all(cards.map(async (c) => {
    const key = c.project + "/" + c.env;
    if (c.host !== "local") { states[key] = "unknown"; return; }
    try {
      const r = await f("/api/projects/" + encodeURIComponent(c.project) + "/environments/" +
        encodeURIComponent(c.env) + "/run-state");
      states[key] = r && r.state;
    } catch (_) { states[key] = "unknown"; }
  }));
  return states;
}

export async function loadEnvironments(root, fetcher, opts) {
  const host = root.querySelector('[data-ref="overview.environments"]');
  if (!host) return null;
  const f = fetcher || defaultFetch;
  const sec = createSection({
    host, statusEl: root.querySelector('[data-ref="overview.environments.status"]'),
    label: "Loading environments…", noun: "environments",
    shimmer: () => shimmerTableHtml(COLUMNS, ["40%", "60%", "60%", "60%", "40%", "50%"], 3),
  });
  return sec.load(({ signal }) => f("/api/deploy/overview", signal ? { signal } : undefined), async (data) => {
    const reg = data && Array.isArray(data.registered) ? new Set(data.registered) : null;
    const cards = (data && data.environments || []).filter((c) => c && c.project && c.env && (!reg || reg.has(c.project)));
    host.innerHTML = tableHtml(cards, {});
    const states = await loadStates(cards, f);
    host.innerHTML = tableHtml(cards, states);
  }, opts);
}
