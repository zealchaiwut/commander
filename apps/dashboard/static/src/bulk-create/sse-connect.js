/* Bulk-create SSE connection (issue #2483, slice 2 of the project.html
 * extraction — see docs/architecture/2.3b-project-html-extraction-plan.md).
 *
 * Moved verbatim in behavior from the inline `_bcConnectSSE` in project.html.
 * The page keeps the `_bc*` state variables; `ctx` is the bridge to them so
 * the logic is testable without the page.
 *
 * ctx: getEventSource/setEventSource, getJobState/setJobState, isPosting,
 *      setPostingComplete, clearJobId (drops localStorage id + _bcJobId),
 *      renderStep2, updateBadge, stopPostPoll, recoverFromStaleJob,
 *      wireWatchdog(es, retry)
 */
export function connectBulkSse(jobId, ctx, EventSourceCtor = globalThis.EventSource) {
  const prev = ctx.getEventSource();
  if (prev) prev.close();
  ctx.setEventSource(null);

  const es = new EventSourceCtor(`/api/tickets/bulk/${jobId}/stream`);
  ctx.setEventSource(es);

  // Client timeout (issue #2412): a dead stream must not leave the UI spinning.
  ctx.wireWatchdog(es, () => connectBulkSse(jobId, ctx, EventSourceCtor));

  es.addEventListener("snapshot", (e) => {
    try {
      ctx.setJobState(JSON.parse(e.data));
      ctx.renderStep2();
      ctx.updateBadge();
    } catch (_) {}
  });

  es.addEventListener("update", (e) => {
    try {
      const event = JSON.parse(e.data);
      const state = ctx.getJobState();
      if (event.type === "ticket_update" && state) {
        state.tickets[event.ticket.index] = event.ticket;
        ctx.renderStep2();
        ctx.updateBadge();
      } else if (event.type === "job_drafts_ready" && state) {
        state.status = "drafts_ready";
        ctx.renderStep2();
        ctx.updateBadge();
      } else if (event.type === "job_done" && state) {
        state.status = "done";
        ctx.stopPostPoll();
        es.close();
        ctx.setEventSource(null);
        if (ctx.isPosting()) {
          // Hang on the posting view so the operator can review results and
          // retry failures; keep the job id so paste-retry can still reach it.
          ctx.setPostingComplete(true);
        } else {
          ctx.clearJobId();
        }
        ctx.renderStep2();
        ctx.updateBadge();
      }
    } catch (_) {}
  });

  es.onerror = () => {
    // A 404 (job gone server-side) is a FATAL EventSource error (readyState
    // CLOSED, no auto-reconnect). With no state, or a stale 'running' state,
    // fall back to the input step. CONNECTING means a transient blip the
    // browser is already retrying — leave that alone.
    if (es.readyState === 2 /* CLOSED */) {
      const st = ctx.getJobState();
      const staleRunning = st && st.status === "running";
      if (!st || staleRunning) {
        es.close();
        if (ctx.getEventSource() === es) ctx.setEventSource(null);
        ctx.recoverFromStaleJob();
      }
    }
  };
  return es;
}
