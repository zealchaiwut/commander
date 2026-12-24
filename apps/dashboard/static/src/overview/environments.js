/* Overview page: environments table (issue #2496).
 *
 * Rows come from the existing GET /api/deploy/overview; per-env status from
 * GET /api/projects/{slug}/environments/{env}/run-state. No new endpoints.
 */
import { esc } from "./needs-attention.js";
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

const NOT_SET_UP = "Not set up yet · Set up in More › Deploy";

/** Group heading: color square, name 17px bold, repo 13px; thicker top line + space above. */
function headingRow(info, first) {
  const color = info.color || "var(--text-muted)";
  return '<tr class="ovt-project" data-ref="overview.environments.group" data-project="' + esc(info.project) + '">' +
    '<th colspan="' + COLUMNS.length + '" scope="colgroup" style="text-align:left;background:var(--surface-2);' +
    "border-top:" + (first ? "0" : "3px solid var(--border)") + ";padding:" + (first ? "10px" : "22px") + ' 10px 10px">' +
    '<span data-ref="overview.environments.swatch" style="display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:8px;vertical-align:middle;background:' + esc(color) + '"></span>' +
    '<strong data-ref="overview.environments.name" style="font-size:17px;font-weight:700;color:var(--text)">' + esc(info.name) + "</strong>" +
    (info.repo ? ' <span data-ref="overview.environments.repo" class="ovt-mono" style="font-size:13px;font-weight:400;margin-left:6px">' + esc(info.repo) + "</span>" : "") +
    "</th></tr>";
}

/** Groups: one per registered project (sidebar order) when `projects` is given, else per card project. */
export function groupsFor(cards, projects) {
  const rows = sortCards(Array.isArray(cards) ? cards : []);
  const by = {};
  rows.forEach((c) => { (by[c.project] = by[c.project] || []).push(c); });
  if (Array.isArray(projects) && projects.length) {
    return projects.map((p) => ({ info: { project: p.project, name: p.name || p.project, repo: p.repo, color: p.color }, cards: by[p.project] || [] }));
  }
  return Object.keys(by).sort().map((k) => ({ info: { project: k, name: k, repo: by[k][0].repo }, cards: by[k] }));
}

/** One table, shared column widths; each project is a heading row. */
export function tableHtml(cards, states, projects) {
  const groups = groupsFor(cards, projects);
  const st = states || {};
  if (!groups.length) return '<p class="ov-empty">No projects.</p>';
  let body = "";
  groups.forEach((g, i) => {
    body += headingRow(g.info, i === 0);
    if (!g.cards.length) {
      body += '<tr data-ref="overview.environments.not-set-up" data-project="' + esc(g.info.project) + '"><td colspan="' + COLUMNS.length +
        '" style="color:var(--text-sub)">' + esc(NOT_SET_UP) + "</td></tr>";
    }
    g.cards.forEach((c) => { body += rowHtml(c, st[c.project + "/" + c.env]); });
  });
  return '<table class="ovt" style="table-layout:fixed;width:100%"><thead><tr>' + COLUMNS.map((c) => "<th>" + esc(c) + "</th>").join("") +
    "</tr></thead><tbody>" + body + "</tbody></table>" + manageLink(groups[0].info.project);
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
    const projects = data && Array.isArray(data.projects) ? data.projects.filter((p) => !reg || reg.has(p.project)) : null;
    host.innerHTML = tableHtml(cards, {}, projects);
    const states = await loadStates(cards, f);
    host.innerHTML = tableHtml(cards, states, projects);
  }, opts);
}
