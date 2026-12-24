/* Mobile Run screen (issue #2934), design ref: M-Run.html. Mobile only (<768px) on
 * /project/<slug>?view=run; on desktop the container is display:none and the page is untouched.
 *   m.run-header  m.run-controls  m.run-now  m.run-tickets  m.run-failed-row
 * Data: the shared status poller (window.commanderStatus, #2922) supplies the run id and
 * dispatchRunCached() the run snapshot. The log tail goes through the poller's limitedFetch
 * (same 3s cadence as the desktop tail). No other timers or fetch paths are added.
 * The Retry sheet (M4) is a separate ticket: failed rows call window.commanderRetrySheet.open(ctx)
 * when present and always dispatch a "commander:retry-sheet" CustomEvent on document. */
(function () {
  "use strict";

  var TAIL_LINES = 4, TAIL_MS = 3000;
  var ACTIVE = { queued: 1, running: 1, paused: 1 };
  var STATUS = {
    queued: ["Queued", "#F4F4F5", "#52525B"], running: ["Running", "#DBEAFE", "#1E40AF"],
    paused: ["Paused", "#FEF3C7", "#92400E"], done: ["Done", "#DCFCE7", "#166534"],
    failed: ["Failed", "#FEE2E2", "#991B1B"], stopped: ["Stopped", "#F4F4F5", "#52525B"],
    interrupted: ["Interrupted", "#FEF3C7", "#92400E"]
  };

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function slugOf(repo) { return String(repo || "").split("/").pop(); }
  function sprintTitle(label) { var m = /^sprint-(\d+(?:\.\d+)?)$/.exec(label || ""); return m ? "Sprint " + m[1] : String(label || ""); }
  function dur(sec) {
    var n = Number(sec);
    if (sec == null || !isFinite(n) || n < 0) return "";
    var s = Math.round(n);
    if (s < 60) return s + "s";
    if (s < 3600) return Math.floor(s / 60) + "m " + (s % 60) + "s";
    return Math.floor(s / 3600) + "h " + Math.floor((s % 3600) / 60) + "m";
  }

  /* Last n non-empty lines of a log body. */
  function lastLines(text, n) {
    var l = String(text || "").split(/\r?\n/).filter(function (x) { return x.trim() !== ""; });
    return l.slice(-(n || TAIL_LINES));
  }

  /* One row per ticket, in run order (ticket_statuses order). */
  function deriveRows(run) {
    if (!run) return [];
    var titles = run.ticket_titles || {}, sizes = run.ticket_sizes || {}, taken = false;
    return (run.ticket_statuses || []).map(function (t) {
      var row = { issue: t.issue, title: titles[String(t.issue)] || "", size: sizes[String(t.issue)] || "",
        status: t.status, failed: t.status === "failed", current: false, step: null, reason: "" };
      if (t.status === "running" && !taken) { taken = true; row.current = true; row.step = run.current_step || null; }
      if (row.failed) {
        var o = (run.outcomes || []).filter(function (x) { return x.issue === t.issue && !x.ok; }).pop();
        var text = String((o && o.detail) || run.error || "").trim();
        var first = text.split("\n").map(function (x) { return x.trim(); }).filter(Boolean)[0] || "Step failed";
        row.reason = (o && o.step ? o.step + " · " : "") + (first.length > 120 ? first.slice(0, 117) + "…" : first);
      }
      return row;
    });
  }

  function counts(run) {
    var c = { done: 0, failed: 0, running: 0, total: 0 };
    (run && run.ticket_statuses || []).forEach(function (t) {
      c.total++;
      if (t.status === "done" || t.status === "passed" || t.status === "uat") c.done++;
      else if (t.status === "failed") c.failed++;
      else if (t.status === "running") c.running++;
    });
    return c;
  }

  function headerHtml(run, slug, stopping) {
    if (!run) return '<header data-ref="m.run-header" class="mr-head"><div class="mr-title">Run</div></header>';
    var st = stopping && ACTIVE[run.status] ? ["Stopping", "#FEF3C7", "#92400E"] : (STATUS[run.status] || [run.status, "#F4F4F5", "#52525B"]);
    var c = counts(run), pct = function (n) { return c.total ? Math.round(n * 100 / c.total) : 0; };
    var meta = [];
    if (run.kind === "overnight") meta.push("Overnight" + (run.overnight_retries != null ? " · retry " + run.overnight_retries + "/2" : ""));
    if (run.started_by) meta.push(run.started_by);
    if (run.resumed_from) {
      var rt = new Date(run.resumed_at || run.started_at || "");
      meta.push("resumed after restart" + (isNaN(rt) ? "" : " " + rt.toLocaleTimeString("en-GB", { timeZone: "Asia/Bangkok", hour: "2-digit", minute: "2-digit", hourCycle: "h23" })));
    }
    var t0 = Date.parse(run.started_at || ""), t1 = Date.parse(run.finished_at || "");
    if (isFinite(t0)) meta.push(dur(((isFinite(t1) ? t1 : Date.now()) - t0) / 1000));
    var active = !!ACTIVE[run.status];
    return '<header data-ref="m.run-header" class="mr-head"><div class="mr-row">' +
      '<a class="mr-back" href="/" aria-label="Back to Now">‹</a>' +
      '<div class="mr-grow"><div class="mr-sub">' + esc(slug) + '</div><div class="mr-title">' + esc(sprintTitle(run.sprint_label)) + "</div></div>" +
      '<span class="mr-chip" data-ref="m.run-status" style="background:' + st[1] + ";color:" + st[2] + '">' + esc(st[0]) + "</span></div>" +
      '<div class="mr-row"><div class="mr-bar"><i style="width:' + pct(c.done) + '%;background:#16A34A"></i><i style="width:' + pct(c.failed) +
      '%;background:#DC2626"></i><i style="width:' + pct(c.running) + '%;background:#2563EB"></i></div><span class="mr-mono">' + c.done + "/" + c.total + "</span></div>" +
      (meta.length ? '<div class="mr-meta">' + meta.map(esc).join(" · ") + "</div>" : "") +
      '<div data-ref="m.run-controls" class="mr-row">' +
      '<button type="button" class="mr-btn mr-grow" data-action="pause"' + (active && run.status === "running" ? "" : " disabled") + ">" +
      (run.status === "paused" || run.pause_pending ? "Pause pending" : "Pause after ticket") + "</button>" +
      '<button type="button" class="mr-btn mr-stop" data-action="stop"' + (active && !stopping ? "" : " disabled") + ">Stop</button></div>" +
      '<div class="mr-confirm" data-ref="m.run-stop-confirm" role="alertdialog" aria-label="Stop this run?" hidden>' +
      '<div class="mr-confirm-t">Stop this run?</div><div class="mr-meta">It stops at the next step boundary.</div>' +
      '<div class="mr-row"><button type="button" class="mr-btn mr-grow" data-action="stop-cancel">Cancel</button>' +
      '<button type="button" class="mr-btn mr-stop mr-grow" data-action="stop-confirm">Stop run</button></div></div>' +
      '<div class="mr-err" role="alert" hidden></div></header>';
  }

  function nowHtml(run, lines) {
    var cur = run && run.status === "running" && run.current_issue != null;
    var body = !cur ? "No active step" : lines && lines.length
      ? esc(lines.join("\n")) : "No log output yet";
    return '<section data-ref="m.run-now" class="mr-card"><div class="mr-row mr-pad"><b>Now</b>' +
      (cur ? '<span class="mr-mono mr-dim">#' + esc(run.current_issue) + "</span>" +
        '<span class="mr-chip" style="background:#DBEAFE;color:#1E40AF">' + esc(run.current_step || "") + "</span>" : "") +
      "</div>" + '<pre class="mr-log' + (lines && lines.length ? "" : " mr-log-empty") + '">' + body + "</pre></section>";
  }

  function rowHtml(r) {
    var mark = r.failed ? '<span style="color:#B91C1C;font-weight:700">✕</span>'
      : r.status === "done" || r.status === "passed" || r.status === "uat" ? '<span style="color:#16A34A">✓</span>'
      : r.current ? '<span style="color:#2563EB">●</span>' : '<span style="color:#A1A1AA">○</span>';
    var title = '<span class="mr-ell' + (r.current ? " mr-bold" : "") + '">' + esc(r.title) + "</span>";
    var tail = r.current ? '<span class="mr-st" style="background:#DBEAFE;color:#1E40AF">' + esc(r.step || "") + "</span>"
      : r.size && !r.failed ? '<span class="mr-st" style="background:#F4F4F5;color:#52525B">' + esc(r.size) + "</span>" : "";
    if (r.failed) {
      return '<a href="#" data-ref="m.run-failed-row" class="mr-trow mr-failed" data-issue="' + esc(r.issue) + '">' + mark +
        '<span class="mr-mono mr-dim">#' + esc(r.issue) + '</span><div class="mr-grow"><div class="mr-ell">' + esc(r.title) +
        '</div><div class="mr-reason">' + esc(r.reason) + '</div></div><span class="mr-chip mr-retry">Retry ›</span></a>';
    }
    return '<div class="mr-trow' + (r.current ? " mr-cur" : "") + '" data-issue="' + esc(r.issue) + '">' + mark +
      '<span class="mr-mono mr-dim">#' + esc(r.issue) + "</span>" + '<span class="mr-grow">' + title + "</span>" + tail + "</div>";
  }

  function ticketsHtml(run) {
    var rows = deriveRows(run);
    return '<section data-ref="m.run-tickets" class="mr-card"><div class="mr-row mr-pad"><b>Tickets</b><span class="mr-sub mr-right">' +
      rows.length + " · run order</span></div>" +
      (rows.length ? rows.map(rowHtml).join("") : '<div class="mr-empty">No tickets</div>') + "</section>";
  }

  var CSS = ".mr-root{display:none}@media (max-width:767px){" +
    "body.mr-active>*:not(.ms-keep):not(.mds-toast):not(.mr-root){display:none!important}" +
    "body.mr-active .mr-root{display:flex;flex-direction:column;gap:14px;padding:0 0 16px;box-sizing:border-box;max-width:100vw;font:14px/1.4 Inter,system-ui,sans-serif;color:var(--text,#18181b)}" +
    ".mr-head{display:flex;flex-direction:column;gap:10px;padding:10px 16px 12px;background:var(--surface,#fff);border-bottom:1px solid var(--border,#e4e4e7)}" +
    ".mr-row{display:flex;align-items:center;gap:8px;min-width:0}.mr-grow{flex:1;min-width:0}.mr-right{margin-left:auto}" +
    ".mr-back{width:44px;height:44px;margin-left:-12px;display:grid;place-items:center;font-size:28px;color:inherit;text-decoration:none}" +
    ".mr-title{font-size:18px;font-weight:700}.mr-sub,.mr-dim{font-size:12px;color:var(--text-sub,#71717a)}.mr-meta{font-size:12px;color:var(--text-sub,#52525b)}" +
    ".mr-chip{font-size:11px;font-weight:600;padding:3px 8px;border-radius:999px;white-space:nowrap}" +
    ".mr-bar{flex:1;height:8px;background:var(--border,#e4e4e7);border-radius:4px;display:flex;overflow:hidden}.mr-bar i{display:block;height:100%}" +
    ".mr-mono{font-family:ui-monospace,Menlo,monospace;font-size:13px}" +
    ".mr-btn{display:inline-flex;align-items:center;justify-content:center;min-height:44px;min-width:44px;padding:0 14px;box-sizing:border-box;border:1px solid var(--border,#d4d4d8);border-radius:10px;background:var(--surface,#fff);color:var(--text,#18181b);font:600 14px Inter,system-ui,sans-serif;cursor:pointer}" +
    ".mr-btn[disabled]{opacity:.5}.mr-stop{color:#b91c1c;border-color:#fca5a5}" +
    ".mr-confirm{padding:12px;border:1px solid #fca5a5;border-radius:12px;background:#fef2f2;display:flex;flex-direction:column;gap:8px}.mr-confirm[hidden],.mr-err[hidden]{display:none}.mr-confirm-t{font-weight:700}" +
    ".mr-err{color:#b91c1c;font-size:12px}" +
    ".mr-card{margin:0 16px;background:var(--surface,#fff);border:1px solid var(--border,#e4e4e7);border-radius:14px;overflow:hidden}" +
    ".mr-pad{padding:12px 14px;min-height:44px;box-sizing:border-box}" +
    ".mr-log{margin:0;background:#18181b;color:#e4e4e7;padding:10px 14px;font:11px/1.7 ui-monospace,Menlo,monospace;white-space:pre-wrap;word-break:break-word;overflow-wrap:anywhere}.mr-log-empty{color:#a1a1aa}" +
    ".mr-trow{display:flex;align-items:center;gap:10px;padding:11px 14px;min-height:44px;box-sizing:border-box;border-top:1px solid var(--border,#f0f0f2);color:inherit;text-decoration:none}" +
    ".mr-ell{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.mr-bold{font-weight:600}" +
    ".mr-cur{background:#eff6ff;box-shadow:inset 3px 0 0 #2563eb}.mr-failed{background:#fef2f2;align-items:flex-start}" +
    ".mr-reason{font-size:12px;color:#991b1b;margin-top:2px}.mr-retry{background:#fff;border:1px solid #fca5a5;color:#991b1b}" +
    ".mr-st{font-size:10px;font-weight:600;padding:2px 6px;border-radius:4px}" +
    ".mr-empty{padding:14px;text-align:center;color:var(--text-sub,#71717a);min-height:44px;box-sizing:border-box}}";

  function mount(doc, win) {
    var loc = win.location;
    var m = /^\/project\/([^/]+)/.exec(loc.pathname);
    if (!m || (new URLSearchParams(loc.search).get("view") || "").toLowerCase() !== "run") return null;
    var slug = decodeURIComponent(m[1]);
    var cs = win.commanderStatus;

    var style = doc.createElement("style");
    style.textContent = CSS;
    doc.head.appendChild(style);
    var host = doc.createElement("div");
    host.className = "mr-root";
    host.setAttribute("data-ref", "m.run");
    host.innerHTML = '<div class="mr-h"></div><div class="mr-n"></div><div class="mr-t"></div>';
    doc.body.appendChild(host);
    doc.body.classList.add("mr-active");

    var st = { run: null, runId: null, lines: null, stopping: false, timer: null, err: "", confirm: false };
    var els = { h: host.querySelector(".mr-h"), n: host.querySelector(".mr-n"), t: host.querySelector(".mr-t") };

    function paintHeader() {
      els.h.innerHTML = headerHtml(st.run, slug, st.stopping);
      var c = els.h.querySelector(".mr-confirm"), e = els.h.querySelector(".mr-err");
      if (c) c.hidden = !st.confirm;
      if (e) { e.textContent = st.err; e.hidden = !st.err; }
    }
    function paint() {
      paintHeader();
      els.n.innerHTML = nowHtml(st.run, st.lines);
      els.t.innerHTML = ticketsHtml(st.run);
    }
    paint();

    function runIdFrom(status) {
      var ps = (status && status.projects) || [];
      for (var i = 0; i < ps.length; i++) {
        if (slugOf(ps[i].project) === slug && ps[i].running && ps[i].running.run_id) return ps[i].running.run_id;
      }
      return null;
    }
    function tailUrl(r) {
      return "/api/sprints/dispatch/" + encodeURIComponent(r.run_id) + "/log?issue=" + encodeURIComponent(r.current_issue) +
        "&step=" + encodeURIComponent(r.current_step) + "&tail=" + TAIL_LINES;
    }
    function stopTimer() { if (st.timer) { win.clearInterval(st.timer); st.timer = null; } }
    function pollTail() {
      var r = st.run;
      if (!r || r.status !== "running" || r.current_issue == null || !r.current_step) { st.lines = null; return Promise.resolve(); }
      var f = cs && cs.limitedFetch ? cs.limitedFetch : win.fetch.bind(win);
      return f(tailUrl(r)).then(function (res) {
        return res.ok ? res.text() : "";
      }).then(function (text) { st.lines = lastLines(text, TAIL_LINES); els.n.innerHTML = nowHtml(st.run, st.lines); })
        .catch(function () { /* keep last good */ });
    }
    function syncTimer() {
      var live = !unmounted && st.run && st.run.status === "running" && !doc.hidden;
      if (live && !st.timer) st.timer = win.setInterval(pollTail, TAIL_MS);
      else if (!live) stopTimer();
    }
    function load(status) {
      var id = runIdFrom(status) || (st.run && ACTIVE[st.run.status] ? st.runId : null);
      if (!id) { st.runId = null; if (st.run && ACTIVE[st.run.status]) st.run = Object.assign({}, st.run); return; }
      st.runId = id;
      var p = cs && cs.dispatchRunCached ? cs.dispatchRunCached(id) : Promise.resolve(null);
      return Promise.resolve(p).then(function (run) {
        if (run) { st.run = run; if (!ACTIVE[run.status]) st.stopping = false; }
        paint(); syncTimer(); return pollTail();
      });
    }
    if (cs) { cs.subscribe(load); cs.start(); }
    doc.addEventListener("visibilitychange", syncTimer);
    /* Unmount: stop the tail timer and drop listeners so nothing leaks after the view goes away. */
    var unmounted = false;
    function unmount() {
      if (unmounted) return;
      unmounted = true;
      stopTimer();
      if (cs && cs.unsubscribe) cs.unsubscribe(load);
      doc.removeEventListener("visibilitychange", syncTimer);
      if (win.removeEventListener) win.removeEventListener("pagehide", unmount);
      doc.body.classList.remove("mr-active");
      if (host.parentNode) host.parentNode.removeChild(host);
    }
    if (win.addEventListener) win.addEventListener("pagehide", unmount);
    host.unmount = unmount;

    host.addEventListener("click", function (ev) {
      var t = ev.target.closest && ev.target.closest("[data-action],[data-ref='m.run-failed-row']");
      if (!t) return;
      if (t.getAttribute("data-ref") === "m.run-failed-row") {
        ev.preventDefault();
        var issue = Number(t.getAttribute("data-issue"));
        var ctx = { issue: issue, sprint: st.run && st.run.sprint_label, runId: st.runId, repo: st.run && st.run.repo,
          row: deriveRows(st.run).filter(function (r) { return r.issue === issue; })[0] || null };
        if (win.commanderRetrySheet && win.commanderRetrySheet.open) win.commanderRetrySheet.open(ctx);
        doc.dispatchEvent(new win.CustomEvent("commander:retry-sheet", { detail: ctx }));
        return;
      }
      var a = t.getAttribute("data-action");
      if (a === "stop") { st.confirm = true; paintHeader(); return; }
      if (a === "stop-cancel") { st.confirm = false; paintHeader(); return; }
      if (a === "stop-confirm" || a === "pause") {
        if (!st.runId) return;
        var act = a === "pause" ? "pause" : "stop";
        st.confirm = false; st.err = "";
        t.disabled = true;
        (win.commanderMobileToken ? win.commanderMobileToken.write : win.fetch.bind(win))("/api/sprints/dispatch/" + encodeURIComponent(st.runId) + "/" + act, { method: "POST" }).then(function (r) {
          if (!r.ok) throw new Error("HTTP " + r.status);
          if (act === "stop") st.stopping = true;
          if (cs && cs.dispatchRunCached) return cs.dispatchRunCached(st.runId, { force: true }).then(function (run) { if (run) st.run = run; });
        }).catch(function (e) { st.err = "Could not " + act + ": " + (e && e.message ? e.message : e); })
          .then(function () { paint(); syncTimer(); });
        paintHeader();
      }
    });
    return host;
  }

  var api = { lastLines: lastLines, deriveRows: deriveRows, headerHtml: headerHtml, nowHtml: nowHtml, ticketsHtml: ticketsHtml,
    mount: mount, TAIL_LINES: TAIL_LINES, TAIL_MS: TAIL_MS, CSS: CSS };
  if (typeof window !== "undefined" && typeof document !== "undefined" && document.querySelector) {
    window.commanderMobileRun = api;
    var go = function () { mount(document, window); };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", go); else go();
  }
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
