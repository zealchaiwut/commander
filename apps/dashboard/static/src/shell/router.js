/* First-paint routing (issue #2855).
 *
 * Reads ?view= synchronously and shows that sub-view directly, so opening
 * /project/x?view=run never renders Plan first. Pure helpers, no DOM.
 */

// ?view= aliases → Sprint-Mgmt sub-view ids. The top tabs are named
// plan/run/history; the sub-view ids are board/running/history.
const _VIEW_TO_SUBVIEW = {
  plan: "board",
  board: "board",
  run: "running",
  running: "running",
  history: "history",
  summary: "history",
};

/** Sub-view id for a query string / view value, or null when not a sub-view. */
export function firstSubView(searchOrView) {
  let v = String(searchOrView || "");
  if (v.charAt(0) === "?" || v.indexOf("=") >= 0) {
    v = new URLSearchParams(v).get("view") || "";
  }
  return _VIEW_TO_SUBVIEW[v.toLowerCase()] || null;
}

/**
 * Render the requested view directly. `show(subView)` is called at most once,
 * with the sub-view named by ?view=, falling back to `fallback` (default Plan; pass null to skip).
 * Returns the sub-view rendered.
 */
export function renderFirstView(search, show, fallback = "board") {
  const sub = firstSubView(search) || fallback;
  if (sub) show(sub);
  return sub;
}
