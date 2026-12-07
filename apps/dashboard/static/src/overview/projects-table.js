/* Overview page: dense projects table (issue #2495).
 *
 * Rows come from GET /api/overview/projects; nothing is hard-coded.
 */
import { esc } from "./needs-attention.js";

export const EMPTY = "—";

export const COLUMNS = ["Project", "Status", "Current sprint", "Progress", "Now on", "Started by",
  "Last run", "Backlog", "1st pass", "Rework"];

const STATUS_LABEL = { running: "Running", idle: "Idle", "uat-pending": "UAT pending" };

/** done/failed/running widths in %, summing to <=100; UAT is counted as done by the API. */
export function progressSegments(counts) {
  const c = counts || {};
  const n = (v) => { const x = Number(v); return Number.isFinite(x) && x > 0 ? x : 0; };
  const done = n(c.done), failed = n(c.failed), running = n(c.running);
  const total = Math.max(n(c.total), done + failed + running);
  if (!total) return { total: 0, done: 0, failed: 0, running: 0, doneCount: 0, failedCount: 0, runningCount: 0 };
  const pct = (v) => Math.round((v / total) * 1000) / 10;
  return { total, done: pct(done), failed: pct(failed), running: pct(running),
    doneCount: done, failedCount: failed, runningCount: running };
}

function val(v) {
  return v == null || v === "" || (typeof v === "number" && !Number.isFinite(v)) ? EMPTY : String(v);
}

export function fmtPct(v) {
  return v == null || !Number.isFinite(Number(v)) ? EMPTY : Math.round(Number(v)) + "%";
}

export function fmtLastRun(ts) {
  if (!ts) return EMPTY;
  const d = new Date(ts);
  if (isNaN(d.getTime())) return EMPTY;
  const mon = d.toLocaleString("en-US", { month: "short" });
  const hm = String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
  const now = new Date();
  const same = d.toDateString() === now.toDateString();
  return same ? "Today " + hm : mon + " " + d.getDate();
}

export function startedByText(p) {
  if (!p.started_by) return EMPTY;
  const s = String(p.started_by);
  if (s === "ui") return "UI";
  if (s === "api") return "API";
  if (s.indexOf("claude-code") === 0) return "Claude Code";
  return s === "unknown" ? "unknown" : s;
}

export function progressHtml(counts) {
  const s = progressSegments(counts);
  const seg = (k, w, c, label) => w ? '<div data-ref="overview.projects-table.seg-' + k + '" style="width:' + w +
    '%;background:' + c + '" title="' + esc(label) + '" aria-label="' + esc(label) + '"></div>' : "";
  return '<div style="display:flex;align-items:center;gap:8px"><div class="ovt-bar" data-ref="overview.projects-table.bar">' +
    seg("done", s.done, "#16A34A", s.doneCount + " done") +
    seg("failed", s.failed, "#DC2626", s.failedCount + " failed") +
    seg("running", s.running, "#2563EB", s.runningCount + " running") +
    '</div><span class="ovt-mono">' + (s.total ? s.doneCount + "/" + s.total : EMPTY) + "</span></div>";
}

export function rowHtml(p) {
  const status = STATUS_LABEL[p.status] || val(p.status);
  const now = p.now_on ? (p.now_on.issue != null ? "#" + p.now_on.issue + " " : "") + val(p.now_on.step) : EMPTY;
  return '<tr data-ref="overview.projects-table.row" data-repo="' + esc(p.repo) + '">' +
    '<td data-ref="overview.projects-table.project"><strong>' + esc(val(p.name)) + '</strong><div class="ovt-mono ovt-sub">' +
    esc(val(p.repo)) + "</div></td>" +
    '<td data-ref="overview.projects-table.status"><span class="ov-chip" data-status="' + esc(p.status) + '">' + esc(status) + "</span></td>" +
    '<td data-ref="overview.projects-table.sprint">' + esc(val(p.sprint)) + "</td>" +
    '<td data-ref="overview.projects-table.progress">' + progressHtml(p.counts) + "</td>" +
    '<td data-ref="overview.projects-table.now-on">' + esc(now) + "</td>" +
    '<td data-ref="overview.projects-table.started-by">' + esc(startedByText(p)) + "</td>" +
    '<td data-ref="overview.projects-table.last-run">' + esc(fmtLastRun(p.last_run)) + "</td>" +
    '<td data-ref="overview.projects-table.backlog">' + esc(val(p.backlog)) + "</td>" +
    '<td data-ref="overview.projects-table.first-pass">' + esc(fmtPct(p.first_pass_rate)) + "</td>" +
    '<td data-ref="overview.projects-table.rework">' + esc(fmtPct(p.rework_rate)) + "</td></tr>";
}

export function tableHtml(projects) {
  const rows = Array.isArray(projects) ? projects : [];
  return '<table class="ovt"><thead><tr>' + COLUMNS.map((c) => "<th>" + esc(c) + "</th>").join("") +
    "</tr></thead><tbody>" + (rows.length ? rows.map(rowHtml).join("") :
      '<tr><td colspan="' + COLUMNS.length + '" class="ov-empty">No projects.</td></tr>') + "</tbody></table>";
}

export async function loadProjects(root, fetcher) {
  const host = root.querySelector('[data-ref="overview.projects-table"]');
  if (!host) return null;
  const f = fetcher || (async (u) => { const r = await fetch(u); if (!r.ok) throw new Error(u + " → " + r.status); return r.json(); });
  try {
    const data = await f("/api/overview/projects");
    host.innerHTML = tableHtml(data.projects);
    return data;
  } catch (e) {
    host.innerHTML = '<p class="ov-error" role="alert">Could not load projects: ' + esc(e.message) + "</p>";
    return null;
  }
}
