/* Activity feed (issue #2997): turns raw stream-json agent logs into one
 * readable line per event, with a Raw toggle back to the original lines.
 * Shared by the Run Now panel and the failure-drawer log excerpt.
 *
 * parseFeed(text|lines) is pure: no DOM, no network.
 * Row shape: { kind: "message"|"read"|"edit"|"ran"|"error"|"text", text, error? }
 */

const _esc = (s) =>
  String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const EDIT_TOOLS = new Set(["Edit", "Write", "MultiEdit", "NotebookEdit"]);
const HIDDEN_TYPES = new Set(["system", "tool_progress", "thinking"]);
const MAX = 140;

const _clip = (s, n = MAX) => (s.length > n ? s.slice(0, n - 1) + "…" : s);

/** First sentence of a message (up to first . ! ? followed by space/end, or first line). */
export function firstSentence(text) {
  const line = (String(text || "").split(/\r?\n/).find((l) => l.trim()) || "").trim();
  const m = /^(.*?[.!?])(\s|$)/.exec(line);
  return _clip(m ? m[1] : line);
}

/** Unwrap an envelope {"raw": "..."} line; else return the line unchanged. */
function _unwrap(line) {
  const s = String(line == null ? "" : line).trim();
  if (s[0] !== "{") return s;
  try {
    const o = JSON.parse(s);
    if (o && typeof o.raw === "string") return o.raw.trim();
  } catch (_) { /* not JSON */ }
  return s;
}

/** Summarise a Bash result; pytest counts become "41 passed / 3 failed". */
export function summarizeResult(content, isError) {
  const text = Array.isArray(content)
    ? content.map((c) => (c && c.text) || "").join("\n")
    : String(content == null ? "" : content);
  const passed = /(\d+)\s+passed/.exec(text);
  const failed = /(\d+)\s+failed/.exec(text);
  if (passed || failed) return `${passed ? passed[1] : 0} passed / ${failed ? failed[1] : 0} failed`;
  const last = text.trim().split(/\r?\n/).filter((l) => l.trim()).pop() || "";
  if (last) return _clip(last.trim(), 80);
  return isError ? "error" : "ok";
}

function _cmdName(cmd) {
  const first = String(cmd || "").trim().split(/\r?\n/)[0];
  return _clip(first, 60);
}

/** Parse stream-json (string with newlines, or array of lines) into feed rows. */
export function parseFeed(input) {
  const lines = Array.isArray(input) ? input : String(input == null ? "" : input).split(/\r?\n/);
  const rows = [];
  const pending = new Map(); // tool_use id -> row (Bash) awaiting a result
  let editRow = null, editFiles = null;

  const push = (row) => { editRow = null; rows.push(row); return row; };

  for (const line of lines) {
    const s = _unwrap(line);
    if (!s) continue;
    let ev;
    try { ev = JSON.parse(s); } catch (_) { ev = null; }
    if (!ev || typeof ev !== "object") {
      if (/^\[(system|thinking|tool_progress)\]/i.test(s)) continue;
      push({ kind: "text", text: _clip(s) });
      continue;
    }
    if (HIDDEN_TYPES.has(ev.type)) continue;

    if (ev.type === "assistant" && ev.message && Array.isArray(ev.message.content)) {
      for (const b of ev.message.content) {
        if (!b || HIDDEN_TYPES.has(b.type)) continue;
        if (b.type === "text" && b.text && b.text.trim()) {
          push({ kind: "message", text: firstSentence(b.text) });
        } else if (b.type === "tool_use") {
          const input = b.input || {};
          if (b.name === "Read") {
            push({ kind: "read", text: `Read ${input.file_path || input.path || ""}`.trim() });
          } else if (EDIT_TOOLS.has(b.name)) {
            const f = input.file_path || input.notebook_path || "";
            if (editRow) editFiles.add(f);
            else {
              editFiles = new Set([f]);
              editRow = rows[rows.push({ kind: "edit", text: "" }) - 1];
            }
            editRow.text = `Edited ${editFiles.size} file${editFiles.size === 1 ? "" : "s"}`;
          } else if (b.name === "Bash") {
            const row = push({ kind: "ran", text: `Ran ${_cmdName(input.command)}` });
            if (b.id) pending.set(b.id, { row, base: row.text });
          } else {
            push({ kind: "ran", text: `Used ${b.name || "tool"}` });
          }
        }
      }
    } else if (ev.type === "user" && ev.message && Array.isArray(ev.message.content)) {
      for (const b of ev.message.content) {
        if (!b || b.type !== "tool_result") continue;
        const p = pending.get(b.tool_use_id);
        if (p) {
          p.row.text = `${p.base} → ${summarizeResult(b.content, b.is_error)}`;
          if (b.is_error) p.row.error = true;
          pending.delete(b.tool_use_id);
        } else if (b.is_error) {
          push({ kind: "error", text: _clip(summarizeResult(b.content, true)), error: true });
        }
      }
    } else if (ev.type === "result" && ev.is_error) {
      push({ kind: "error", text: _clip(String(ev.result || ev.subtype || "error")), error: true });
    } else if (ev.type === "error") {
      const m = ev.error && ev.error.message ? ev.error.message : ev.message || "error";
      push({ kind: "error", text: _clip(String(m)), error: true });
    }
  }
  return rows;
}

/** True when any line is a stream-json object (so the feed view applies). */
export function hasStreamJson(text) {
  return String(text || "").split(/\r?\n/).some((l) => {
    const s = _unwrap(l);
    if (s[0] !== "{") return false;
    try { const o = JSON.parse(s); return !!(o && typeof o.type === "string"); } catch (_) { return false; }
  });
}

export function feedRowsHtml(rows) {
  if (!rows.length) return `<div class="af-empty">No activity yet</div>`;
  return rows.map((r) =>
    `<div class="af-row af-${_esc(r.kind)}${r.error ? " af-error" : ""}"${r.error ? ' style="color:var(--red,#b42318)"' : ""}>${_esc(r.text)}</div>`).join("");
}

/** Body markup (not the toggle): feed rows, or the original lines when raw. */
export function feedBodyHtml(text, raw) {
  return raw ? _esc(text) : feedRowsHtml(parseFeed(text));
}

/** Raw/Feed toggle button — one component, same markup everywhere. */
export function feedToggleHtml(raw) {
  return `<button type="button" class="btn sm af-toggle" aria-pressed="${raw ? "true" : "false"}">${raw ? "Feed" : "Raw"}</button>`;
}

// Raw-mode preference is shared so all panels switch together.
let _raw = false;
export function isRaw() { return _raw; }
export function setRaw(v) { _raw = !!v; }

/** Click handler wiring: toggles raw mode and calls rerender(). */
export function feedInit(doc, rerender) {
  if (!doc || doc.__activityFeedInit) return;
  doc.__activityFeedInit = true;
  doc.addEventListener("click", (e) => {
    const t = e.target && e.target.closest && e.target.closest(".af-toggle");
    if (!t) return;
    _raw = !_raw;
    if (typeof rerender === "function") rerender();
  });
}
