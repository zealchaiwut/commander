// Design-system components (issue #3002). Pure functions returning HTML strings,
// so they render identically in the browser and under Node tests.
import { fmtDate } from "../run/run-dates.js";

export const CHIP_STATES = ["running", "done", "failed", "waiting", "idle"];

export function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

/** Sentence case: first letter upper, rest lower. */
export function sentenceCase(s) {
  const t = String(s ?? "").trim();
  return t ? t.charAt(0).toUpperCase() + t.slice(1).toLowerCase() : "";
}

/** variant: "primary" (black, one per view) | "secondary" | "link" (blue). */
export function Button({ label, variant = "secondary", disabled = false } = {}) {
  const v = ["primary", "secondary", "link"].includes(variant) ? variant : "secondary";
  return `<button type="button" class="ds-btn ds-btn--${v}"${disabled ? " disabled" : ""}>${esc(label)}</button>`;
}

export function Chip({ state = "idle", label } = {}) {
  const s = CHIP_STATES.includes(state) ? state : "idle";
  return `<span class="ds-chip ds-chip--${s}">${esc(sentenceCase(label ?? s))}</span>`;
}

export function Switch({ label, checked = false, disabled = false } = {}) {
  return `<label class="ds-switch"><input type="checkbox" role="switch"${checked ? " checked" : ""}${disabled ? " disabled" : ""}>`
    + `<span class="ds-switch__track" aria-hidden="true"></span><span class="ds-switch__label">${esc(label)}</span></label>`;
}

export function Segmented({ options = [], value } = {}) {
  const items = options.map((o) => {
    const on = o === value;
    return `<button type="button" class="ds-seg__item${on ? " is-active" : ""}" aria-pressed="${on}">${esc(o)}</button>`;
  }).join("");
  return `<div class="ds-seg" role="group">${items}</div>`;
}

/** Card with sentence-case title, body HTML, and optional timestamp via the shared date formatter. */
export function Card({ title, body = "", timestamp, now } = {}) {
  const when = timestamp ? `<span class="ds-card__time">${esc(fmtDate(timestamp, now))}</span>` : "";
  return `<section class="ds-card"><header class="ds-card__head"><h3>${esc(sentenceCase(title))}</h3>${when}</header>`
    + `<div class="ds-card__body">${body}</div></section>`;
}

export function EmptyState({ title, hint = "" } = {}) {
  return `<div class="ds-empty"><h3>${esc(sentenceCase(title))}</h3>${hint ? `<p>${esc(hint)}</p>` : ""}</div>`;
}

export function Field({ label, id, value = "", hint = "", error = "" } = {}) {
  const fid = esc(id || String(label ?? "").toLowerCase().replace(/\W+/g, "-"));
  return `<div class="ds-field${error ? " has-error" : ""}"><label for="${fid}">${esc(label)}</label>`
    + `<input id="${fid}" type="text" value="${esc(value)}">`
    + (error ? `<p class="ds-field__error">${esc(error)}</p>` : hint ? `<p class="ds-field__hint">${esc(hint)}</p>` : "") + `</div>`;
}
