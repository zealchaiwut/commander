/* Deploy tab on the design system (issue #3006). Pure helpers, testable under Node. */
import { fmtDate } from "../run/run-dates.js";
import { Chip } from "../design/components.js";

/** Map an env run state or Render deploy status onto a design-system chip state. */
export function deployChipState(status) {
  const s = String(status ?? "").toLowerCase();
  if (s === "running" || s === "building" || s === "queued" || s === "deploying") return "running";
  if (s === "live" || s === "success" || s === "done") return "done";
  if (s === "failed" || s === "failure" || s === "error") return "failed";
  if (s === "waiting" || s === "pending") return "waiting";
  return "idle";
}

/** Chip markup for a status; keeps the element id/aria wiring the Deploy tab updates. */
export function deployChipHtml(status, id) {
  const html = Chip({ state: deployChipState(status), label: status || "idle" });
  return html.replace("<span ", `<span${id ? ` id="${id}"` : ""} role="status" aria-live="polite" `);
}

/** Shared date formatter; "—" when absent or unparseable. */
export function deployDate(ts, now) {
  if (!ts) return "—";
  return fmtDate(ts, now) || String(ts);
}

/** Run `action` only when `confirmFn` returns truthy. Returns whether it ran. */
export function confirmThen(confirmFn, message, action) {
  if (!confirmFn(message)) return false;
  action();
  return true;
}
