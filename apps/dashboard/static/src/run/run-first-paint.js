/* Run view first-paint states (issue #2927).
 *
 * The Run view must not claim "No active run" before the S1 shared status
 * poller (shell/status-poller.js) has delivered its first snapshot. Header and
 * ticket list both derive their load state from that one poller, so they flip
 * from skeleton to content together. No fetch of its own.
 *
 * Skeleton heights mirror the loaded header (.run-hdr) and ticket rows so the
 * swap does not shift layout. Artboard ref: Run.html › run.header, run.tickets.
 */

/** "loading" until the poller has a snapshot; "error" if the poll failed first; else "ready". */
export function runLoadState(poller = globalThis.commanderStatus) {
  if (!poller || typeof poller.getLatest !== "function") return "ready"; // no shared poller: nothing to wait on
  if (poller.getLatest()) return "ready";
  if (typeof poller.getError === "function" && poller.getError()) return "error";
  return "loading";
}

const BAR = (w, h = 12) =>
  `<span class="run-skel" style="display:inline-block;width:${w};height:${h}px;border-radius:6px;background:var(--surface-2,#eee)"></span>`;

export function runHeaderSkeletonHtml() {
  return `<section class="card run-hdr run-skeleton" data-ref="run.header.skeleton" aria-busy="true" ` +
    `style="min-height:112px">` +
    `<div class="run-hdr-top">${BAR("72px", 22)}${BAR("140px", 22)}</div>` +
    `<div class="run-hdr-barrow">${BAR("100%", 10)}</div>` +
    `<div class="run-hdr-counters">${BAR("260px")}</div></section>`;
}

export function runTicketsSkeletonHtml(rows = 4) {
  const row = `<div class="row" style="padding:12px 16px;min-height:40px">${BAR("60%", 14)}</div>`;
  return `<section class="card run-skeleton" data-ref="run.tickets.skeleton" aria-busy="true" ` +
    `style="background:var(--surface);border:1px solid var(--border);border-radius:10px">` +
    `<div style="padding:12px 16px;min-height:40px">${BAR("80px", 16)}</div>${row.repeat(rows)}</section>`;
}

export function runErrorHtml() {
  return `<section class="card run-load-error" data-ref="run.load-error" role="alert" style="padding:16px">` +
    `Could not load the run. <button class="btn sm run-retry-load" type="button">Retry</button></section>`;
}

/** Skeleton/error HTML for a non-ready state, or null when content should render. */
export function runPlaceholderHtml(state, kind) {
  if (state === "ready") return null;
  if (state === "error") return kind === "header" ? runErrorHtml() : "";
  return kind === "header" ? runHeaderSkeletonHtml() : runTicketsSkeletonHtml();
}

const _e = (v) => String(v ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

export const BASELINE_RECORD_URL =
  "https://github.com/zealchaiwut/commander/blob/develop/docs/features/sprint-manager.md";

/** Amber chip when no test baseline exists (#3001); "" otherwise. Never shows the file path. */
export function baselineChipHtml(status) {
  if (!status || status.exists !== false) return "";
  return `<a class="chip run-baseline-chip" data-ref="running.baseline.chip" href="${BASELINE_RECORD_URL}" ` +
    `target="_blank" rel="noopener" style="background:var(--amber-bg,rgba(245,158,11,.18));` +
    `color:var(--amber,#d97706);text-decoration:none">No test baseline: record one</a>`;
}

/** Idle-card skeleton: shown only while /api/run/idle is in flight (#3058). */
export function runIdleSkeletonHtml() {
  return `<section class="card run-skeleton" data-ref="run.idle.skeleton" aria-busy="true" ` +
    `style="padding:16px;display:grid;gap:10px;background:var(--surface);border:1px solid var(--border);border-radius:10px">` +
    `${BAR("160px", 16)}${BAR("70%")}${BAR("120px", 28)}</section>`;
}
