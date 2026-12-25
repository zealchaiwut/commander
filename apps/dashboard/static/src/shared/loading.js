/* Shared loading components (issue #3103): top progress bar, spinner + words,
 * shimmer placeholders, and a per-section loader that handles the whole
 * loading -> filled / failed(+Retry) life cycle. Styles live in css/tokens.css
 * (.ld-*). Any page can use these; nothing here is Overview specific.
 */

export const STILL_AFTER_MS = 10000;
export const TIMEOUT_MS = 45000;

function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

/** Words beside the heading: "Loading projects…", then "Still loading… 12 s" from 10 s. */
export function loadingText(label, elapsedMs, stillAfterMs) {
  const after = stillAfterMs == null ? STILL_AFTER_MS : stillAfterMs;
  if (elapsedMs >= after) return "Still loading… " + Math.floor(elapsedMs / 1000) + " s";
  return label;
}

export function spinnerHtml(extraClass) {
  return '<span class="ld-spin' + (extraClass ? " " + extraClass : "") +
    '" data-ref="loading.spinner" role="presentation"></span>';
}

export function statusHtml(text) {
  return spinnerHtml() + '<span class="ld-text" data-ref="loading.text">' + esc(text) + "</span>";
}

/** A grey shimmering block; width is any CSS length. */
export function shimmerBlock(width, extra) {
  return '<span class="ld-shimmer" data-ref="loading.shimmer" style="width:' + esc(width) + ";" + (extra || "") + '"></span>';
}

/** Shimmering list rows shaped like the Needs attention rows: pill, pill, line, two buttons. */
export function shimmerListHtml(n) {
  const widths = ["300px", "260px", "320px", "240px"];
  let h = '<ul class="ov-list ld-skel-list" aria-hidden="true">';
  for (let i = 0; i < n; i++) {
    h += '<li class="ov-row ld-skel-row">' + shimmerBlock("74px", "height:20px;border-radius:10px") +
      shimmerBlock("112px", "height:20px;border-radius:10px") +
      '<span style="flex:1;min-width:0">' + shimmerBlock(widths[i % widths.length], "height:10px;max-width:100%") + "</span>" +
      shimmerBlock("82px", "height:26px;border-radius:6px") + shimmerBlock("64px", "height:26px;border-radius:6px") + "</li>";
  }
  return h + "</ul>";
}

/** Shimmering table: the real header cells, shimmering body rows. widths: one CSS width per column. */
export function shimmerTableHtml(columns, widths, rows) {
  let h = '<table class="ovt ld-skel-table" aria-hidden="true"><thead><tr>' +
    columns.map((c) => "<th>" + esc(c) + "</th>").join("") + "</tr></thead><tbody>";
  for (let i = 0; i < rows; i++) {
    h += "<tr>" + columns.map((_, j) => "<td>" + shimmerBlock(widths[j % widths.length] || "70%", "height:10px") + "</td>").join("") + "</tr>";
  }
  return h + "</tbody></table>";
}

/** Failure panel: the reason and a Retry button (wired by createSection). */
export function errorHtml(label, reason) {
  return '<div class="ld-error" role="alert" data-ref="loading.error"><span>Could not load ' + esc(label) + ": " +
    esc(reason) + '</span> <button type="button" class="ld-retry" data-ref="loading.retry">Retry</button></div>';
}

/* ---- Top bar: one shared bar, visible while any section is loading ---- */
const _bars = new WeakMap();

export function loadingBar(doc) {
  const d = doc || globalThis.document;
  if (!d) return { begin() {}, end() {}, active: () => 0 };
  if (_bars.has(d)) return _bars.get(d);
  let n = 0;
  let el = null;
  const ensure = () => {
    if (el && el.isConnected !== false) return el;
    el = d.createElement("div");
    el.className = "ld-bar";
    el.setAttribute("data-ref", "loading.bar");
    el.setAttribute("role", "progressbar");
    el.setAttribute("aria-label", "Loading");
    el.hidden = true;
    el.innerHTML = '<div class="ld-bar-fill"></div>';
    (d.body || d.documentElement).insertBefore(el, (d.body || d.documentElement).firstChild);
    return el;
  };
  const bar = {
    begin() { n++; ensure().hidden = false; },
    end() { n = Math.max(0, n - 1); if (!n && el) el.hidden = true; },
    active: () => n,
  };
  _bars.set(d, bar);
  return bar;
}

/** Spinner shown in place of a count until it is known. */
export function setCountPending(el) {
  if (!el) return;
  el.innerHTML = spinnerHtml("ld-spin-sm");
  el.setAttribute("aria-busy", "true");
  el.hidden = false;
}

/** Show the known count; null/undefined hides the pill rather than showing it empty. */
export function setCount(el, value) {
  if (!el) return;
  el.removeAttribute("aria-busy");
  if (value == null || value === "") { el.textContent = ""; el.hidden = true; return; }
  el.textContent = String(value);
  el.hidden = false;
}

/**
 * One independently loading section.
 *   host      element that holds the content (gets aria-busy while loading)
 *   statusEl  element beside the heading for spinner + words
 *   label     "Loading projects…" text; noun is used in "Could not load <noun>"
 *   shimmer   () => html placeholder shaped like the real content
 * section.load(task, render, { background }) runs task({signal}) and render(data).
 * First load shows shimmer; background loads keep current rows and never shimmer.
 * A failure or 45 s timeout shows the reason + Retry; the shimmer never runs forever.
 */
export function createSection(opts) {
  const { host, statusEl, label, noun, shimmer } = opts;
  const doc = host && host.ownerDocument;
  const timeoutMs = opts.timeoutMs == null ? TIMEOUT_MS : opts.timeoutMs;
  const stillMs = opts.stillAfterMs == null ? STILL_AFTER_MS : opts.stillAfterMs;
  const bar = opts.bar || loadingBar(doc);
  let last = null;
  let seq = 0;
  let hasData = false;

  function setBusy(on) {
    if (host) { if (on) host.setAttribute("aria-busy", "true"); else host.removeAttribute("aria-busy"); }
  }
  function clearStatus() { if (statusEl) { statusEl.innerHTML = ""; statusEl.removeAttribute("data-loading"); } }

  async function load(task, render, o) {
    last = { task, render };
    const background = !!(o && o.background) && hasData;
    const my = ++seq;
    let tick = null, tm = null;
    const started = Date.now();
    const ctl = typeof AbortController !== "undefined" ? new AbortController() : null;
    if (!background) {
      setBusy(true);
      bar.begin();
      if (host) host.innerHTML = shimmer ? shimmer() : "";
      if (statusEl) { statusEl.setAttribute("data-loading", "1"); statusEl.innerHTML = statusHtml(label); }
      tick = setInterval(() => {
        const t = statusEl && statusEl.querySelector && statusEl.querySelector(".ld-text");
        if (t) t.textContent = loadingText(label, Date.now() - started, stillMs);
      }, 1000);
    }
    try {
      const data = await Promise.race([
        Promise.resolve().then(() => task({ signal: ctl && ctl.signal })),
        new Promise((_, rej) => {
          tm = setTimeout(() => { if (ctl) ctl.abort(); rej(new Error("Timed out after " + Math.round(timeoutMs / 1000) + " s")); }, timeoutMs);
        }),
      ]);
      if (my !== seq) return null;
      await render(data);
      hasData = true;
      return data;
    } catch (e) {
      if (my !== seq) return null;
      if (background) return null; // keep the rows on screen
      if (host) host.innerHTML = errorHtml(noun || label, (e && e.message) || String(e));
      const btn = host && host.querySelector && host.querySelector('[data-ref="loading.retry"]');
      if (btn) btn.addEventListener("click", () => load(last.task, last.render));
      return null;
    } finally {
      clearTimeout(tm);
      if (tick) clearInterval(tick);
      if (!background) { clearStatus(); setBusy(false); bar.end(); }
    }
  }
  return { load, hasData: () => hasData };
}
