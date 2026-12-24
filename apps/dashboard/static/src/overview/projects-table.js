/* Overview page: dense projects table (issue #2495).
 *
 * Rows come from GET /api/overview/projects; nothing is hard-coded.
 */
import { esc } from "./needs-attention.js";
import { providerPillHtml } from "../shared/provider-pill.js";
import { createSection, shimmerTableHtml } from "../shared/loading.js";

export const EMPTY = "—";

export const COLUMNS = ["Project", "Status", "Current sprint", "Progress", "Now on", "Started by",
  "Last run", "Backlog", "1st pass"];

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

export function fmtDuration(sec) {
  const n = Number(sec);
  if (!Number.isFinite(n) || n < 0) return "";
  const m = Math.round(n / 60);
  return m >= 60 ? Math.floor(m / 60) + "h " + String(m % 60).padStart(2, "0") + "m" : Math.max(m, 1) + "m";
}

/** Legend such as "7 done, 2 failed, 1 running, 7 queued". */
export function legendText(counts) {
  const s = progressSegments(counts);
  if (!s.total) return "";
  const queued = Math.max(0, s.total - s.doneCount - s.failedCount - s.runningCount);
  return [s.doneCount + " done", s.failedCount && s.failedCount + " failed",
    s.runningCount && s.runningCount + " running", queued && queued + " queued"].filter(Boolean).join(", ");
}

function sprintHref(p, label) {
  const m = /^sprint-(\d+)/.exec(label || "");
  return m ? "/project/" + encodeURIComponent(p.slug || String(p.repo || "").split("/").pop()) + "/sprint-mgmt?sprint=" + m[1] : null;
}

function sprintName(label) { return String(label || "").replace(/^sprint-/, "Sprint "); }

/** Current-sprint cell: running → label, UAT pending → link to the sprint awaiting sign-off,
 *  idle → "Last sprint done/failed". Never a bare dash when a sprint is known. */
export function sprintCellHtml(p) {
  if (p.status === "uat-pending" && (p.uat_sprint || p.sprint)) {
    const label = p.uat_sprint || p.sprint;
    const href = sprintHref(p, label);
    const t = esc(sprintName(label)) + " · awaiting sign-off";
    return href ? '<a data-ref="overview.projects-table.sprint-link" href="' + esc(href) + '">' + t + "</a>" : t;
  }
  if (p.status === "idle" && p.last_sprint) {
    return '<span data-ref="overview.projects-table.last-sprint" data-result="' + esc(p.last_sprint.status) + '">Last sprint ' +
      esc(p.last_sprint.status) + "</span><div class=\"ovt-sub\">" + esc(sprintName(p.last_sprint.label)) + "</div>";
  }
  if (p.status === "running" && p.sprint) {
    const href = sprintHref(p, p.sprint);
    const t = esc(val(p.sprint));
    return href ? '<a data-ref="overview.projects-table.sprint-link" href="' + esc(href + "&view=run") + '">' + t + "</a>" : t;
  }
  return esc(val(p.sprint));
}

export function progressHtml(counts, opts) {
  const o = opts || {};
  const legend = legendText(counts);
  const s = progressSegments(counts);
  if (!s.total) return '<span data-ref="overview.projects-table.progress-empty">' + EMPTY + "</span>";
  const seg = (k, w, c, label) => w ? '<div data-ref="overview.projects-table.seg-' + k + '" style="width:' + w +
    '%;background:' + c + '" title="' + esc(label) + '" aria-label="' + esc(label) + '"></div>' : "";
  return '<div style="display:flex;align-items:center;gap:8px"><div class="ovt-bar" data-ref="overview.projects-table.bar">' +
    seg("done", s.done, "var(--green)", s.doneCount + " done") +
    seg("failed", s.failed, "var(--red)", s.failedCount + " failed") +
    seg("running", s.running, "var(--blue)", s.runningCount + " running") +
    '</div><span class="ovt-mono">' + (s.total ? s.doneCount + "/" + s.total : EMPTY) + "</span></div>" +
    (legend && !o.noLegend ? '<div class="ovt-sub" data-ref="overview.projects-table.legend">' + esc(legend) + "</div>" : "");
}

/** Idle projects have nothing in flight: no bar, just a dash (#3060). */
function shownCounts(p) {
  const c = p.counts || {};
  if (p.status === "idle") return null;
  if (p.progress && Number.isFinite(p.progress.total)) {
    return Object.assign({}, c, { done: p.progress.done || 0, total: p.progress.total });
  }
  return p.counts;
}

function lastRunText(p) {
  const base = fmtLastRun(p.last_run);
  const d = fmtDuration(p.last_run_duration_sec);
  const text = d && base !== EMPTY ? base + ", " + d : base;
  const result = p.status === "idle" && p.last_sprint && p.last_sprint.status;
  return result && text !== EMPTY ? text + " · " + result : text;
}

export function rowHtml(p) {
  const status = STATUS_LABEL[p.status] || val(p.status);
  const now = p.now_on ? (p.now_on.issue != null ? "#" + p.now_on.issue + " " : "") + val(p.now_on.step) : EMPTY;
  return '<tr data-ref="overview.projects-table.row" data-repo="' + esc(p.repo) + '">' +
    '<td data-ref="overview.projects-table.project"><strong>' + esc(val(p.name)) + '</strong><div class="ovt-mono ovt-sub">' +
    esc(val(p.repo)) + "</div></td>" +
    '<td data-ref="overview.projects-table.status"><span class="ov-chip" data-status="' + esc(p.status) + '">' + esc(status) + "</span>" +
      (p.status === "running" ? providerPillHtml(p.provider) : "") + "</td>" +
    '<td data-ref="overview.projects-table.sprint">' + sprintCellHtml(p) + "</td>" +
    '<td data-ref="overview.projects-table.progress">' + progressHtml(shownCounts(p)) + "</td>" +
    '<td data-ref="overview.projects-table.now-on">' + esc(now) + "</td>" +
    '<td data-ref="overview.projects-table.started-by">' + esc(startedByText(p)) + "</td>" +
    '<td data-ref="overview.projects-table.last-run">' + esc(lastRunText(p)) + "</td>" +
    '<td data-ref="overview.projects-table.backlog">' + esc(val(p.backlog)) + "</td>" +
    '<td data-ref="overview.projects-table.first-pass">' + esc(fmtPct(p.first_pass_rate)) + "</td></tr>";
}

export function tableHtml(projects) {
  const rows = Array.isArray(projects) ? projects : [];
  return '<table class="ovt"><thead><tr>' + COLUMNS.map((c) => "<th>" + esc(c) + "</th>").join("") +
    "</tr></thead><tbody>" + (rows.length ? rows.map(rowHtml).join("") :
      '<tr><td colspan="' + COLUMNS.length + '" class="ov-empty">No projects.</td></tr>') + "</tbody></table>";
}

export async function loadProjects(root, fetcher, opts) {
  const host = root.querySelector('[data-ref="overview.projects-table"]');
  if (!host) return null;
  const f = fetcher || (async (u, init) => { const r = await fetch(u, init); if (!r.ok) throw new Error(u + " → " + r.status); return r.json(); });
  const sec = createSection({
    host, statusEl: root.querySelector('[data-ref="overview.projects.status"]'),
    label: "Loading projects…", noun: "projects",
    shimmer: () => shimmerTableHtml(COLUMNS, ["70%", "60%", "50%", "70%", "50%", "40%", "50%", "30%", "30%"], 4),
  });
  return sec.load(({ signal }) => f("/api/overview/projects", { signal }), (data) => {
    host.innerHTML = tableHtml(data.projects);
  }, opts);
}
