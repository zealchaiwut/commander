/* Auto-refresh + live/stale header state (issue #2908).
 *
 * Pure helpers. Auto-refresh defaults to on (30 s) and "off" is neutral, not
 * red. The Live chip and the "Showing data from N min ago" label are mutually
 * exclusive: a live connection means the data is fresh, so stale text is
 * suppressed.
 */
export const DEFAULT_AR_INTERVAL = 30;
export const AR_INTERVALS = [1, 2, 5, 10, 15, 30, 60];

/** Interval (seconds) from a stored value; unset/invalid → 30, explicit 0 → off. */
export function resolveAutoRefreshInterval(raw) {
  if (raw === null || raw === undefined || raw === "") return DEFAULT_AR_INTERVAL;
  const n = parseInt(raw, 10);
  if (n === 0) return 0;
  return AR_INTERVALS.includes(n) ? n : DEFAULT_AR_INTERVAL;
}

/** Which of the Live chip / stale hint to show. Never both. */
export function headerFreshness(liveState, staleText) {
  const live = liveState === "live";
  // Stale text is shown only while Paused ("offline"); never while Live or pending.
  const paused = liveState === "offline" || liveState === "paused";
  return { showLive: live, staleText: paused ? staleText || "" : "" };
}
