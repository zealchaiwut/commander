/* Mobile Now screen (issue #2933), design ref: M-Now.html. Mobile only (<768px); on desktop the
 * container is display:none and the Overview page is untouched.
 *   m.running       one card per running sprint, from the shared /api/status poller (#2922)
 *   m.needs-you     Failed→Retry · Merge→Finish · Not ready→Fix, rows from /api/overview/attention
 *   m.idle-projects projects with no running sprint
 * First paint comes from the last snapshot kept in localStorage (server side /api/status is itself
 * served from the #2923 snapshot cache); live poller data then replaces it in place. */
(function () {
  "use strict";

  var CACHE_KEY = "commander.mobile.now";
  var ACTIONS = { failed: "Retry", merge: "Finish", not_ready: "Fix" };
  var COLORS = ["#3B82F6", "#8B5CF6", "#F59E0B", "#10B981", "#EC4899", "#14B8A6"];

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function slugOf(repo) { return String(repo || "").split("/").pop(); }
  function nameOf(repo) {
    return slugOf(repo).split(/[-_]/).filter(Boolean).map(function (w) { return w.charAt(0).toUpperCase() + w.slice(1); }).join(" ");
  }
  function colorOf(repo) {
    var h = 0, s = String(repo || "");
    for (var i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
    return COLORS[h % COLORS.length];
  }
  function sprintNum(label) { var m = /(\d+(?:\.\d+)?)$/.exec(label || ""); return m ? m[1] : label || ""; }

  /* Group /api/status projects: running (one per running sprint) vs idle. */
  function groupStatus(status) {
    var running = [], idle = [];
    ((status && status.projects) || []).forEach(function (p) {
      if (!p || !p.project) return;
      if (p.running) running.push({ repo: p.project, run: p.running });
      else idle.push({ repo: p.project });
    });
    return { running: running, idle: idle };
  }

  /* Needs-you rows: only Failed / Merge / Not ready, each mapped to its single action button. */
  function needsYou(rows) {
    return (Array.isArray(rows) ? rows : []).filter(function (r) { return r && ACTIONS[r.type]; })
      .map(function (r) {
        var acts = r.actions || [];
        var type = r.type;
        var want = type === "failed" ? "retry" : type === "merge" ? "finish" : "fix_readiness";
        var act = acts.filter(function (a) { return a.type === want; })[0] || null;
        return { row: r, type: type, label: ACTIONS[type], action: act };
      });
  }

  function runningHtml(it) {
    var r = it.run, total = r.total || (r.done + r.failed + r.running + r.queued) || 0;
    var pct = function (n) { return total ? Math.round((n || 0) * 100 / total) : 0; };
    var line = r.current_issue != null
      ? '<span class="mn-mono">#' + esc(r.current_issue) + "</span> " + esc(r.current_step || "") + (r.step_elapsed ? " · " + esc(r.step_elapsed) : "")
      : esc(r.status || "");
    return '<a class="mn-card mn-run" href="/project/' + encodeURIComponent(slugOf(it.repo)) + '?view=run" data-repo="' + esc(it.repo) + '">' +
      '<div class="mn-row"><span class="mn-dot" style="background:' + colorOf(it.repo) + '"></span><b>' + esc(nameOf(it.repo)) + "</b>" +
      '<span class="mn-sub">Sprint ' + esc(sprintNum(r.label)) + "</span></div>" +
      '<div class="mn-row" style="margin-top:10px"><div class="mn-bar"><i style="width:' + pct(r.done) + '%;background:#16A34A"></i><i style="width:' + pct(r.failed) +
      '%;background:#DC2626"></i><i style="width:' + pct((r.running || 0) + 0) + '%;background:#2563EB"></i></div><span class="mn-mono">' + (r.done || 0) + "/" + total + "</span></div>" +
      '<div class="mn-line">' + line + (r.failed ? ' · <span style="color:#991B1B">' + r.failed + " failed</span>" : "") + "</div></a>";
  }

  function needsHtml(n) {
    var r = n.row, what = r.ticket != null ? '<span class="mn-mono">#' + esc(r.ticket) + "</span> " + esc(r.title || "") : esc(r.sprint || r.title || "");
    var meta = [r.project, r.reason].filter(Boolean).join(" · ");
    var chip = { failed: "background:#FEE2E2;color:#991B1B", merge: "background:#DCFCE7;color:#166534", not_ready: "background:#FEF3C7;color:#92400E" }[n.type];
    return '<div class="mn-need" data-id="' + esc(r.id) + '" data-type="' + esc(n.type) + '"><div class="mn-row" style="padding:10px 14px">' +
      '<span class="mn-chip" style="' + chip + '">' + esc(r.type === "merge" ? "Merge" : r.type === "failed" ? "Failed" : "Not ready") + "</span>" +
      '<div class="mn-grow"><div class="mn-what">' + what + '</div><div class="mn-meta">' + esc(meta) + "</div></div>" +
      '<button type="button" class="mn-btn" data-action="' + esc(n.label.toLowerCase()) + '">' + esc(n.label) + "</button></div>" +
      '<div class="mn-err" role="alert" hidden></div></div>';
  }

  function idleHtml(it) {
    return '<div class="mn-card mn-idle"><span class="mn-dot" style="background:' + colorOf(it.repo) + '"></span><b class="mn-grow">' + esc(nameOf(it.repo)) +
      '</b><a class="mn-btn" href="/project/' + encodeURIComponent(slugOf(it.repo)) + '?view=plan">Plan</a></div>';
  }

  function setHtml(el, html) { if (el.innerHTML !== html) el.innerHTML = html; } // no-op when unchanged: no flash on refresh

  function render(host, status, attention) {
    var g = groupStatus(status), ny = needsYou(attention && attention.rows);
    setHtml(host.querySelector('[data-ref="m.running"]'), '<div class="mn-h">RUNNING · ' + g.running.length + "</div>" +
      (g.running.length ? g.running.map(runningHtml).join("") : '<div class="mn-empty" data-ref="m.running.empty">Nothing running</div>'));
    setHtml(host.querySelector('[data-ref="m.needs-you"]'), '<div class="mn-h">NEEDS YOU · ' + ny.length + "</div>" +
      (ny.length ? '<div class="mn-card" style="overflow:hidden">' + ny.map(needsHtml).join("") + "</div>" : '<div class="mn-empty">All clear</div>'));
    setHtml(host.querySelector('[data-ref="m.idle-projects"]'), '<div class="mn-h">IDLE</div>' +
      (g.idle.length ? g.idle.map(idleHtml).join("") : '<div class="mn-empty">No idle projects</div>'));
    host._needs = ny;
  }

  var CSS = ".mn-root{display:none}@media (max-width:767px){" +
    "[data-ref=\"overview.root\"]{display:none!important}" +
    ".mn-root{display:flex;flex-direction:column;gap:16px;padding:4px 16px 16px;box-sizing:border-box;max-width:100vw;font:14px/1.4 Inter,system-ui,sans-serif;color:var(--text,#18181b)}" +
    ".mn-root section{display:flex;flex-direction:column;gap:8px;min-height:44px}" +
    ".mn-h{font-size:12px;font-weight:700;color:var(--text-sub,#52525b);letter-spacing:.04em}" +
    ".mn-card{display:block;box-sizing:border-box;padding:14px;background:var(--surface,#fff);border:1px solid var(--border,#e4e4e7);border-radius:12px;color:inherit;text-decoration:none;min-height:44px}" +
    ".mn-idle{display:flex;align-items:center;gap:10px;padding:8px 14px}" +
    ".mn-row{display:flex;align-items:center;gap:8px}.mn-grow{flex:1;min-width:0}" +
    ".mn-dot{width:10px;height:10px;border-radius:3px;flex:none}.mn-sub,.mn-meta{font-size:12px;color:var(--text-sub,#71717a)}" +
    ".mn-bar{flex:1;height:8px;background:var(--border,#e4e4e7);border-radius:4px;display:flex;overflow:hidden}.mn-bar i{display:block;height:100%}" +
    ".mn-mono{font-family:ui-monospace,Menlo,monospace;font-size:13px}.mn-line{font-size:13px;color:var(--text-sub,#52525b);margin-top:8px;min-height:18px}" +
    ".mn-need+.mn-need{border-top:1px solid var(--border,#f0f0f2)}.mn-chip{font-size:11px;font-weight:600;padding:3px 8px;border-radius:999px;white-space:nowrap}" +
    ".mn-what{font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}" +
    ".mn-btn{display:inline-flex;align-items:center;justify-content:center;min-width:64px;min-height:44px;padding:0 14px;box-sizing:border-box;border:1px solid var(--text,#18181b);border-radius:10px;background:var(--text,#18181b);color:var(--bg,#fff);font:600 14px Inter,system-ui,sans-serif;text-decoration:none;cursor:pointer}" +
    ".mn-btn[disabled]{opacity:.5}.mn-err{color:#b91c1c;font-size:12px;padding:0 14px 10px}.mn-err[hidden]{display:none}" +
    ".mn-stale{position:fixed;left:16px;right:16px;bottom:calc(64px + env(safe-area-inset-bottom,0px));padding:8px 12px;border-radius:10px;background:#FEF3C7;color:#92400E;font-size:12px;text-align:center;pointer-events:none;z-index:5}.mn-stale[hidden]{display:none}" +
    ".mn-empty{padding:14px;border:1px dashed var(--border,#e4e4e7);border-radius:12px;text-align:center;color:var(--text-sub,#71717a);min-height:44px;box-sizing:border-box}}";

  function readCache() {
    try { return JSON.parse(localStorage.getItem(CACHE_KEY) || "null"); } catch (_) { return null; }
  }
  function writeCache(c) { try { localStorage.setItem(CACHE_KEY, JSON.stringify(c)); } catch (_) { /* quota */ } }

  function mount(doc) {
    var style = doc.createElement("style");
    style.textContent = CSS;
    doc.head.appendChild(style);
    var host = doc.createElement("div");
    host.className = "mn-root";
    host.setAttribute("data-ref", "m.now");
    host.innerHTML = '<section data-ref="m.running"></section><section data-ref="m.needs-you"></section><section data-ref="m.idle-projects"></section>';
    var stale = doc.createElement("div");
    stale.className = "mn-stale"; stale.setAttribute("role", "status"); stale.setAttribute("data-ref", "m.now.error"); stale.hidden = true;
    stale.textContent = "Can't refresh · showing last snapshot";
    host.appendChild(stale);
    var anchor = doc.querySelector('[data-ref="overview.root"]');
    anchor.parentNode.insertBefore(host, anchor);

    var cache = readCache() || {};
    var state = { status: cache.status || null, attention: cache.attention || null };
    render(host, state.status, state.attention); // first paint: cached snapshot, no spinner

    function paint() { render(host, state.status, state.attention); writeCache(state); }
    function loadAttention() {
      return fetch("/api/overview/attention").then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      }).then(function (d) { state.attention = { rows: d.rows || [] }; paint(); }).catch(function () { /* keep last good */ });
    }
    var sig = null;
    function onStatus(st) {
      state.status = st;
      stale.hidden = true;
      var s = JSON.stringify((st.projects || []).map(function (p) { return [p.project, p.needs_attention && p.needs_attention.count]; }));
      paint();
      if (s !== sig) { sig = s; loadAttention(); }
    }
    var cs = window.commanderStatus;
    if (cs) { cs.subscribe(onStatus); if (cs.onError) cs.onError(function () { stale.hidden = false; }); cs.start(); }
    loadAttention();

    host.addEventListener("click", function (ev) {
      var btn = ev.target.closest && ev.target.closest(".mn-need .mn-btn");
      if (!btn) return;
      var el = btn.closest(".mn-need"), err = el.querySelector(".mn-err");
      var n = (host._needs || []).filter(function (x) { return x.row.id === el.getAttribute("data-id"); })[0];
      var act = n && n.action;
      if (!act) { err.textContent = "Action no longer available."; err.hidden = false; return; }
      if (!act.url) { window.location.href = act.href; return; } // Finish / Fix: existing page handlers
      btn.disabled = true; err.hidden = true;
      var tk = window.commanderMobileToken;
      (tk ? tk.write : fetch)(act.url, { method: act.method || "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(act.body || {}) })
        .then(function (r) {
          if (!r.ok) return r.text().then(function (t) { throw new Error(t || "HTTP " + r.status); });
          state.attention = { rows: (state.attention.rows || []).filter(function (x) { return x.id !== n.row.id; }) };
          paint(); loadAttention();
        }).catch(function (e) {
          err.textContent = e && e.tokenError ? e.message : n.label + " failed: " + (e && e.message ? e.message : e);
          err.hidden = false; btn.disabled = false;
        });
    });
  }

  var api = { groupStatus: groupStatus, needsYou: needsYou, ACTIONS: ACTIONS, render: render, CSS: CSS };
  if (typeof window !== "undefined" && typeof document !== "undefined" && document.querySelector) {
    window.commanderMobileNow = api;
    var go = function () { if (document.querySelector('[data-ref="overview.root"]')) mount(document); };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", go); else go();
  }
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
