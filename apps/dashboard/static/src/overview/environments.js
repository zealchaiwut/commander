/* Overview page: environments table + disabled Remote dispatch placeholder (issue #2496).
 *
 * Rows come from the existing GET /api/deploy/overview; per-env status from
 * GET /api/projects/{slug}/environments/{env}/run-state. No new endpoints.
 */
import { esc } from "./needs-attention.js";

export const EMPTY = "—";
export const COLUMNS = ["Project", "Env", "Branch", "Commit", "Status", "Port", "Drift vs develop"];
const ENV_ORDER = { prd: 0, uat: 1 };
const STATUS = {
  running: { label: "Running", bg: "#DCFCE7", fg: "#166534" },
  stopped: { label: "Stopped", bg: "#FEE2E2", fg: "#991B1B" },
  unknown: { label: "Unknown", title: "Status unknown: this environment is not hosted on this machine, so its run state cannot be checked.", bg: "#F4F4F5", fg: "#52525B" },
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
  return { text: n + (n === 1 ? " commit behind" : " commits behind"), behind: true };
}

export function rowHtml(card, state) {
  const k = statusKey(state);
  const s = STATUS[k];
  const d = driftInfo(card.commits_behind);
  const driftCell = d.behind
    ? '<span class="ov-chip" style="background:#FEF3C7;color:#92400E">' + esc(d.text) + "</span>"
    : esc(d.text);
  return '<tr data-ref="overview.environments.row" data-project="' + esc(card.project) + '" data-env="' + esc(card.env) + '">' +
    "<td><strong>" + esc(card.project) + "</strong></td>" +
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

function tbl(rows, states) {
  return '<table class="ovt"><thead><tr>' + COLUMNS.map((c) => "<th>" + esc(c) + "</th>").join("") +
    "</tr></thead><tbody>" + rows.map((c) => rowHtml(c, (states || {})[c.project + "/" + c.env])).join("") + "</tbody></table>";
}


/** Grouped by project; drift/problem rows first, the rest behind an expander. */
export function tableHtml(cards, states) {
  const rows = sortCards(Array.isArray(cards) ? cards : []);
  const st = states || {};
  if (!rows.length) return '<p class="ov-empty">No projects.</p>';
  const groups = [];
  rows.forEach((c) => {
    let g = groups[groups.length - 1];
    if (!g || g.project !== c.project) { g = { project: c.project, rows: [] }; groups.push(g); }
    g.rows.push(c);
  });
  const out = groups.map((g) => {
    const bad = g.rows.filter((c) => isProblem(c, st[c.project + "/" + c.env]));
    const ok = g.rows.filter((c) => !bad.includes(c));
    return '<div data-ref="overview.environments.group" data-project="' + esc(g.project) + '" style="padding:8px 10px">' +
      '<div style="font-weight:600;margin-bottom:4px">' + esc(g.project) + "</div>" +
      (bad.length ? tbl(bad, st) : '<div class="ov-empty" data-ref="overview.environments.all-clear">All environments in sync</div>') +
      (ok.length ? '<details data-ref="overview.environments.expander"><summary>' + ok.length + " more environment" +
        (ok.length === 1 ? "" : "s") + "</summary>" + tbl(ok, st) + "</details>" : "") + "</div>";
  }).join("");
  return out + manageLink(groups[0].project);
}

function manageLink(project) {
  return '<div style="padding:8px 10px"><a data-ref="overview.environments.manage" href="/project/' + encodeURIComponent(project) + '/deploy' +
    '">Manage in More, Deploy</a></div>';
}

async function defaultFetch(u) {
  const r = await fetch(u);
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

export async function loadEnvironments(root, fetcher) {
  const host = root.querySelector('[data-ref="overview.environments"]');
  if (!host) return null;
  const f = fetcher || defaultFetch;
  if (host.style) host.style.minHeight = "220px"; // reserve space so the page does not jump while loading
  host.innerHTML = '<div class="skel-block" role="status" aria-busy="true" aria-label="Loading environments"><div class="skel skel-row" style="width:92%"></div><div class="skel skel-row" style="width:80%"></div></div>';
  try {
    const data = await f("/api/deploy/overview");
    const reg = data && Array.isArray(data.registered) ? new Set(data.registered) : null;
    const cards = (data && data.environments || []).filter((c) => c && c.project && c.env && (!reg || reg.has(c.project)));
    host.innerHTML = tableHtml(cards, {});
    const states = await loadStates(cards, f);
    host.innerHTML = tableHtml(cards, states);
    return data;
  } catch (e) {
    host.innerHTML = '<p class="ov-error" role="alert">Could not load environments: ' + esc(e.message) + "</p>";
    return null;
  }
}
