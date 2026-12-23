/* Plan readiness: client-side store + wording for the server's single
 * sprint readiness object (issue #2843).
 *
 * The backend (services/sprint_manager/readiness.py, surfaced as
 * `sprint_readiness` on GET /api/sprints/{label}/preflight) is the only place
 * readiness is computed. The checklist, the card chip, the Run button and the
 * focus guide all read it from here, so they cannot disagree.
 */

const _store = new Map();

export function planSetReadiness(label, rd) {
  if (rd) _store.set(label, rd); else _store.delete(label);
}
export function planGetReadiness(label) {
  return _store.get(label) || null;
}

const _fmtH = (h) => (Number.isInteger(h) ? String(h) : String(Math.round(h * 10) / 10));

/** Count of tickets with no estimate, from the server's readiness object. */
export function planUnestimatedCount(rd) {
  const c = ((rd && rd.checks) || []).find((x) => x.key === "unestimated");
  return c ? c.count || 0 : 0;
}

/**
 * Estimate wording. All tickets missing -> "not estimated"; some missing ->
 * "~1.2h + 2 not estimated"; none missing -> "about 4.5h of 3h estimate".
 */
export function planEstimateText(rd) {
  if (!rd) return "";
  const missing = planUnestimatedCount(rd);
  const total = rd.ticket_count || 0;
  if (missing > 0 && missing >= total) return "not estimated";
  if (missing > 0) return `~${_fmtH(rd.estimate_hours)}h + ${missing} not estimated`;
  return `about ${_fmtH(rd.estimate_hours)}h of ${_fmtH(rd.budget_hours)}h estimate`;
}

const _created = new Map();
export function planSetCreatedAt(label, ts) {
  if (ts) _created.set(label, ts); else _created.delete(label);
}

/** "draft for N days" once a draft is older than 7 days, else "". */
export function planDraftAgeText(createdAt, now = Date.now()) {
  const ms = Date.parse(createdAt || "");
  if (isNaN(ms)) return "";
  const days = Math.floor((now - ms) / 86400000);
  return days > 7 ? `draft for ${days} days` : "";
}
export function planDraftAgeFor(label, now) {
  return planDraftAgeText(_created.get(label), now);
}

/**
 * "Sprint 166 not ready: add AC to 13 tickets, trim 4.5h" for a not-ready
 * sprint; "Sprint 166 ready to run" only when every check passes.
 */
export function planReadinessSentence(display, rd) {
  if (!rd) return `${display}: checking readiness`;
  if (rd.ready) return `${display} ready to run`;
  const parts = [];
  for (const c of rd.checks || []) {
    if (c.ok) continue;
    if (c.key === "missing-ac") parts.push(`add AC to ${c.count} ticket${c.count === 1 ? "" : "s"}`);
    else if (c.key === "unestimated") parts.push(`estimate ${c.count} ticket${c.count === 1 ? "" : "s"}`);
    else if (c.key === "collisions") parts.push(`resolve ${c.count} branch collision${c.count === 1 ? "" : "s"}`);
    else if (c.key === "budget") {
      const over = Math.round(((rd.estimate_minutes - rd.budget_minutes) / 60) * 10) / 10;
      parts.push(`trim ${_fmtH(over)}h`);
    }
  }
  return `${display} not ready: ${parts.join(", ")}`;
}

const _SIZE_MIN = { S: 5, M: 15, L: 30, XL: 60 };

/** "size-L" / "l" -> "L"; null when not a size. */
export function planSizeLetter(size) {
  const m = /^(?:size-)?(S|M|L|XL)$/i.exec(String(size || "").trim());
  return m ? m[1].toUpperCase() : null;
}

/** Size chip text with minutes, e.g. "L, 30m". `sizeMinutes(letter)` is optional. */
export function planSizeChipText(size, sizeMinutes) {
  const letter = planSizeLetter(size);
  if (!letter) return "";
  let mins = typeof sizeMinutes === "function" ? sizeMinutes(letter) : 0;
  if (!mins) mins = _SIZE_MIN[letter];
  return `${letter}, ${mins}m`;
}
