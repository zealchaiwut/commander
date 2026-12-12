/* Issues page row actions (UX-B7, #2847).
 * Close lives in a row menu; closing shows an 8s Undo toast instead of a modal. */
export const UNDO_TOAST_MS = 8000;

export function toggleRowMenu(btn) {
  const menu = btn.nextElementSibling;
  if (!menu) return;
  const open = menu.hidden;
  document.querySelectorAll(".ticket-row-menu").forEach((m) => { m.hidden = true; });
  menu.hidden = !open;
  btn.setAttribute("aria-expanded", String(open));
}

async function _post(fetchFn, action, num, repo) {
  const res = await fetchFn(
    `/api/issues/${num}/${action}?repo=${encodeURIComponent(repo)}`,
    { method: "POST" }
  );
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
}

/** Close an issue, then offer Undo for 8 seconds. Undo reopens it. */
export async function closeIssueWithUndo({ num, repo, fetchFn, showToast, onClosed, onRestored }) {
  try {
    await _post(fetchFn, "close", num, repo);
  } catch (e) {
    showToast(`Failed to close #${num}: ${e.message}`, "error");
    return false;
  }
  if (onClosed) onClosed(num);
  showToast(`Closed #${num}`, "success", {
    label: "Undo",
    handler: async () => {
      try {
        await _post(fetchFn, "reopen", num, repo);
        if (onRestored) onRestored(num);
      } catch (e) {
        showToast(`Failed to restore #${num}: ${e.message}`, "error");
      }
    },
  }, { duration: UNDO_TOAST_MS });
  return true;
}
