/* One progress selector for Plan row, Run header, sidebar pill and Overview (#2968).
 *
 * done/total come only from the server snapshot's `progress` ({done, total});
 * nothing is recounted client-side. `fallback` is used only when the snapshot
 * carries no progress yet.
 */
export function snapshotProgress(snap, fallback) {
  const p = snap && snap.progress;
  if (p && Number.isFinite(p.total)) return { done: p.done || 0, total: p.total };
  const f = fallback || {};
  return { done: f.done || 0, total: f.total || 0 };
}

export function progressText(snap, fallback) {
  const { done, total } = snapshotProgress(snap, fallback);
  return `${done}/${total}`;
}
