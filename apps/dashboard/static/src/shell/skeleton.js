/* Skeleton placeholders (UX-B7, #2847). Replace "Loading…" text so a view
 * never reads as empty while data is in flight. Styles: .skel in tokens.css. */
export function skeletonHtml(rows = 3, label = "Loading") {
  const bars = Array.from({ length: rows }, (_, i) =>
    `<div class="skel skel-row" style="width:${92 - i * 12}%"></div>`).join("");
  return `<div class="skel-block" role="status" aria-busy="true" aria-label="${label}">${bars}</div>`;
}
