/* Bulk-create SSE client watchdog (issue #2412).
 *
 * EventSource never surfaces ":keepalive" comments, so a dead stream looks
 * identical to a quiet one. The watchdog fires `onTimeout` when no real frame
 * arrives within `ms`; call `touch()` on every frame and `stop()` when done.
 */
export const BC_SSE_FIRST_FRAME_MS = 20000;
export const BC_SSE_IDLE_MS = 120000;

export function createSseWatchdog(ms, onTimeout, timers = globalThis) {
  let handle = null;
  let stopped = false;
  const arm = (delay) => {
    if (handle !== null) timers.clearTimeout(handle);
    handle = timers.setTimeout(() => {
      handle = null;
      if (!stopped) onTimeout();
    }, delay);
  };
  arm(ms);
  return {
    touch(nextMs = ms) {
      if (!stopped) arm(nextMs);
    },
    stop() {
      stopped = true;
      if (handle !== null) timers.clearTimeout(handle);
      handle = null;
    },
  };
}

export const BC_SSE_TIMEOUT_MESSAGE =
  "Lost connection to the bulk-create stream (no response from the server). The job may still be running.";

/** Render a visible error + Retry button into `host`. Returns the button. */
export function showSseTimeoutError(host, onRetry, doc = globalThis.document) {
  if (!host) return null;
  host.innerHTML = "";
  host.classList.remove("hidden");
  host.setAttribute("role", "alert");
  const msg = doc.createElement("span");
  msg.textContent = BC_SSE_TIMEOUT_MESSAGE + " ";
  const btn = doc.createElement("button");
  btn.type = "button";
  btn.textContent = "Retry";
  btn.className = "bc-bulk-btn";
  btn.addEventListener("click", () => {
    host.classList.add("hidden");
    onRetry();
  });
  host.appendChild(msg);
  host.appendChild(btn);
  return btn;
}
