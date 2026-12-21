/* Bulk create on the design system (issue #3007). Pure helpers, testable under Node. */
import { esc } from "../design/components.js";

/** Repo to preselect: the current project always wins over a saved default. */
export function pickRepo(repos, currentSlug) {
  const list = (repos || []).filter(Boolean);
  return list.find((r) => String(r).split("/").pop() === currentSlug) || list[0] || "";
}

/** Red block listing drafts rejected as human-only. Empty string when none. */
export function rejectedBlockHtml(tickets) {
  const rej = (tickets || []).filter((t) => t && t.state === "rejected_human");
  if (!rej.length) return "";
  const items = rej.map((t) => {
    const steps = (t.human_steps || []).map((s) => `<li>${esc(s)}</li>`).join("");
    return `<div class="ds-card bc-rej-item" data-index="${esc(t.index)}">`
      + `<b>${esc(t.title || String(t.prompt || "").slice(0, 120))}</b>`
      + `<div class="bc-rejected-reason">${esc(t.human_reason || t.error || "")}</div>`
      + (steps ? `<ul class="bc-rejected-steps">${steps}</ul>` : "") + "</div>";
  }).join("");
  return `<section class="bc-rej-block" data-ref="m.create-rejected" role="region" aria-label="Needs a human: not ticketed">`
    + `<div class="bc-rej-head">Needs a human: not ticketed · ${rej.length}</div>${items}</section>`;
}

/** Checkbox markup for a draft card; checked when selected. */
export function draftCheckboxHtml(index, selected) {
  return `<input type="checkbox" class="bc-draft-check" id="bc-check-${esc(index)}" aria-label="Include draft"`
    + `${selected ? " checked" : ""} onchange="_bcDraftCheckChange(${Number(index)}, this.checked)">`;
}
