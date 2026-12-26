/**
 * Resync from GitHub button + "Last synced" line (issue #2881).
 * Pure helpers take injected fetch/toast/clock so they are testable in Node.
 */

export const STALE_AFTER_MS = 5 * 60 * 1000;
export const TICK_MS = 30 * 1000;

/** "Last synced 2 min ago", or "" when never synced. */
export function lastSyncedText(iso, now) {
  if (!iso) return "";
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return "";
  const mins = Math.max(0, Math.floor(((now == null ? Date.now() : now) - t) / 60000));
  return mins < 1 ? "Last synced just now" : "Last synced " + mins + " min ago";
}

export function isStale(iso, now) {
  const t = Date.parse(iso || "");
  if (Number.isNaN(t)) return false;
  return (now == null ? Date.now() : now) - t > STALE_AFTER_MS;
}

export function syncedToastText(res) {
  const n = (res.added || 0) + (res.changed || 0) + (res.removed || 0);
  return n === 0 ? "Already up to date" : "Synced " + n + " change" + (n === 1 ? "" : "s");
}

/**
 * Run one resync and drive the button through idle -> Syncing -> idle.
 * @returns {Promise<boolean>} true on success
 */
export async function runResync({ project, button, fetchFn, toast, reload, onSynced, inline, clock, setTimeoutFn }) {
  if (button.disabled) return false;
  const idleLabel = button.textContent;
  let ok = false, resultLabel = "", isError = false;
  button.disabled = true;
  button.textContent = inline ? "⟳ Syncing…" : "Syncing";
  button.setAttribute("aria-busy", "true");
  try {
    const resp = await fetchFn("/api/mirror/resync?project=" + encodeURIComponent(project), {
      method: "POST",
      headers: { "X-Commander-Client": "dashboard" },
    });
    let body = null;
    try { body = await resp.json(); } catch (_) { /* non-JSON error body */ }
    if (!resp.ok) {
      const retry = resp.headers && resp.headers.get && resp.headers.get("Retry-After");
      const reason = (body && body.detail) || (resp.status === 429 && retry
        ? "Retry in " + retry + "s" : "HTTP " + resp.status);
      throw new Error(reason);
    }
    if (!inline) toast(syncedToastText(body), "success");
    if (onSynced) onSynced(body.last_synced_at);
    if (reload) await reload();
    ok = true;
    if (inline) {
      const d = new Date(clock ? clock() : Date.now());
      const hh = String(d.getHours()).padStart(2, "0");
      const mm = String(d.getMinutes()).padStart(2, "0");
      resultLabel = "Synced " + hh + ":" + mm;
    }
  } catch (e) {
    const msg = e && e.message ? e.message : String(e);
    if (inline) { resultLabel = "Resync failed: " + msg; isError = true; }
    else toast("Resync failed: " + msg, "error");
  } finally {
    button.disabled = false;
    button.removeAttribute("aria-busy");
    if (inline && resultLabel) {
      button.textContent = resultLabel;
      if (button.classList) button.classList.toggle("is-error", isError);
      (setTimeoutFn || setTimeout)(() => {
        button.textContent = idleLabel;
        if (button.classList) button.classList.remove("is-error");
      }, isError ? 8000 : 5000);
    } else {
      button.textContent = idleLabel;
    }
  }
  return ok;
}

/** Render the "Last synced" line; stale -> existing stale hint after 5 min. */
export function renderSyncedLine(el, iso, now) {
  if (!el) return;
  const stale = isStale(iso, now);
  el.textContent = lastSyncedText(iso, now);
  el.classList.toggle("is-stale", stale);
  el.hidden = !el.textContent;
}

/** Wire button + line; ticks every 30 s. Returns {setSynced, stop}. */
export function initResync({ button, line, getProject, fetchFn, toast, reload, setIntervalFn, clock, inline }) {
  let iso = null;
  const now = () => (clock ? clock() : Date.now());
  const paint = () => renderSyncedLine(line, iso, now());
  const timer = (setIntervalFn || setInterval)(paint, TICK_MS);
  button.addEventListener("click", () => {
    if (!getProject()) return; // #3073: project not known yet
    runResync({
      project: getProject(), button, fetchFn, toast, reload, inline, clock,
      onSynced: (ts) => { iso = ts || iso; paint(); },
    });
  });
  return {
    setSynced(ts) { if (ts) { iso = ts; paint(); } },
    stop() { clearInterval(timer); },
  };
}
