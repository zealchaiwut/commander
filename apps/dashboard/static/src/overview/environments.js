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
  unknown: { label: "Unknown", bg: "#F4F4F5", fg: "#52525B" },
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
    '<td class="ovt-mono">' + esc(shortSha(card.git_sha)) + "</td>" +
    '<td><span class="ov-chip" data-status="' + k + '" style="background:' + s.bg + ";color:" + s.fg + '">' + s.label + "</span></td>" +
    '<td class="ovt-mono">' + esc(card.port == null ? EMPTY : card.port) + "</td>" +
    "<td>" + driftCell + "</td></tr>";
}

export function sortCards(cards) {
  return cards.slice().sort((a, b) => String(a.project).localeCompare(String(b.project)) ||
    (ENV_ORDER[a.env] ?? 9) - (ENV_ORDER[b.env] ?? 9));
}

export function tableHtml(cards, states) {
  const rows = sortCards(Array.isArray(cards) ? cards : []);
  const body = rows.length
    ? rows.map((c) => rowHtml(c, (states || {})[c.project + "/" + c.env])).join("")
    : '<tr><td colspan="' + COLUMNS.length + '" class="ov-empty">No projects.</td></tr>';
  return '<table class="ovt"><thead><tr>' + COLUMNS.map((c) => "<th>" + esc(c) + "</th>").join("") +
    "</tr></thead><tbody>" + body + "</tbody></table>";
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
  host.innerHTML = '<p class="ov-empty" role="status">Loading environments…</p>';
  try {
    const data = await f("/api/deploy/overview");
    const cards = (data && data.environments || []).filter((c) => c && c.project && c.env);
    host.innerHTML = tableHtml(cards, {});
    const states = await loadStates(cards, f);
    host.innerHTML = tableHtml(cards, states);
    return data;
  } catch (e) {
    host.innerHTML = '<p class="ov-error" role="alert">Could not load environments: ' + esc(e.message) + "</p>";
    return null;
  }
}
