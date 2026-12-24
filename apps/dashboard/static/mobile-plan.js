/* Mobile Plan screen, read-mostly half (issue #2942), design ref: M-Plan.html. Mobile only (<768px)
 * on /project/<slug>?view=plan (or board); on desktop the container is display:none, the page is untouched.
 *   m.project-switcher  m.plan-running  m.plan-merge  m.plan-draft-ready  m.plan-draft-not-ready  m.plan-retry
 * Data: running sprint + project list come from the shared status poller (window.commanderStatus, #2922);
 * drafts / merge / retry rows come from the server board snapshot GET /api/board?project= (#2923), fetched
 * on mount, on project switch and when the running sprint changes. No timer is started here.
 * Merge + sign off, Fix readiness and Retry failed are wired in #2943 (write calls go through
 * window.commanderMobileToken.write, #2936). The Run button on a ready
 * draft calls window.commanderDispatchSheet.open(ctx) when present and always dispatches a
 * "commander:open-dispatch" CustomEvent on document (M7 listens). No drag and drop on mobile. */
(function () {
  "use strict";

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
  function sprintTitle(label) { var m = /(\d+(?:\.\d+)?)$/.exec(label || ""); return "Sprint " + (m ? m[1] : label || ""); }
  function labelNames(t) {
    return ((t && t.labels) || []).map(function (l) { return String(l && l.name != null ? l.name : l).toLowerCase(); });
  }
  function sizeOf(t) {
    var n = labelNames(t).filter(function (l) { return /^size-/.test(l); })[0];
    return n ? n.slice(5).toUpperCase() : "";
  }
  function hoursText(h) {
    var n = Number(h);
    if (!isFinite(n) || n <= 0) return "";
    var m = Math.round(n * 60);
    return "~" + (m >= 60 ? Math.floor(m / 60) + "h" + (m % 60 ? " " + (m % 60) + "m" : "") : m + "m");
  }

  /* Draft readiness comes from the server's sprint_readiness (same object desktop uses, via preflight).
   * A missing goal never blocks Run. Over budget is the only failure that can still be run, after a confirm. */
  function draftReadiness(card, rd) {
    if (!rd) return { state: rd === false ? "unavailable" : "checking", ready: false, canRun: false, overBudget: false, issues: [] };
    var failing = (rd.checks || []).filter(function (c) { return !c.ok; });
    var blocking = failing.filter(function (c) { return c.key !== "budget"; });
    var over = failing.some(function (c) { return c.key === "budget"; });
    var issues = failing.map(function (c) { return c.text; });
    if (!(card && card.tickets || []).length) { blocking = blocking.concat([{}]); issues.unshift("no tickets"); }
    return { state: "ok", ready: !!rd.ready && !blocking.length, canRun: !blocking.length, overBudget: over, issues: issues };
  }

  /* Project chips from the poller's project list; the active slug first-class. */
  function projectChips(status, activeSlug) {
    return ((status && status.projects) || []).filter(function (p) { return p && p.project; })
      .map(function (p) { return { repo: p.project, slug: slugOf(p.project), name: nameOf(p.project), on: slugOf(p.project) === activeSlug }; });
  }

  /* The running row for the active project, from the poller. */
  function runningFor(status, slug) {
    var ps = (status && status.projects) || [];
    for (var i = 0; i < ps.length; i++) if (slugOf(ps[i].project) === slug && ps[i].running) return ps[i].running;
    return null;
  }

  /* [data-ref M-Plan.html › m.project-switcher] */
  function switcherHtml(chips) {
    return '<div data-ref="m.project-switcher" class="mp-switch">' + chips.map(function (c) {
      return '<button type="button" class="mp-proj' + (c.on ? " on" : "") + '" data-slug="' + esc(c.slug) + '"' + (c.on ? ' aria-pressed="true"' : ' aria-pressed="false"') + '>' +
        '<span class="mp-sq" style="background:' + colorOf(c.repo) + '"></span>' + esc(c.name) + "</button>";
    }).join("") + "</div>";
  }

  /* [M-Plan.html › m.plan-running] */
  function runningHtml(run, slug) {
    if (!run) return "";
    var total = run.total || ((run.done || 0) + (run.failed || 0) + (run.running || 0) + (run.queued || 0)) || 0;
    var pct = function (n) { return total ? Math.round((n || 0) * 100 / total) : 0; };
    return '<section class="mp-sec"><div class="mp-h">RUNNING</div>' +
      '<a data-ref="m.plan-running" class="mp-card mp-row mp-link" href="/project/' + encodeURIComponent(slug) + '/sprint-mgmt?view=run">' +
      '<span class="mp-dot"></span><b>' + esc(sprintTitle(run.label)) + "</b>" +
      '<div class="mp-bar"><i style="width:' + pct(run.done) + '%;background:#16A34A"></i><i style="width:' + pct(run.failed) + '%;background:#DC2626"></i></div>' +
      '<span class="mp-mono">' + (run.done || 0) + "/" + total + '</span><span class="mp-dim">›</span></a></section>';
  }

  /* [M-Plan.html › m.plan-merge] render-only; wired in #2943 */
  function mergeHtml(cards, summaries) {
    if (!cards.length) return "";
    return '<section class="mp-sec"><div class="mp-h">READY TO MERGE</div>' + cards.map(function (c) {
      var s = (summaries && summaries[c.label]) || {}, pr = s.pr_number || (c.branch_status && c.branch_status.pr_number);
      var ts = c.tickets || [];
      return '<div data-ref="m.plan-merge" class="mp-card mp-pad mp-col" data-label="' + esc(c.label) + '">' +
        '<div class="mp-row"><b>' + esc(sprintTitle(c.label)) + '</b><span class="mp-dim">' + ts.length + "/" + ts.length + " done</span>" +
        (pr ? '<span class="mp-mono mp-right">PR #' + esc(pr) + "</span>" : "") + "</div>" +
        '<div class="mp-row"><button type="button" class="mp-btn mp-pri mp-grow" data-action="merge"' + (busy(c.label) ? " disabled" : "") + '>Merge + sign off</button>' +
        '<button type="button" class="mp-btn" data-action="preview"' + (busy(c.label) ? " disabled" : "") + '>Preview</button></div>' + statusHtml(c.label, UI) + '</div>';
    }).join("") + "</section>";
  }

  function ticketRow(t) {
    var sz = sizeOf(t);
    return '<div class="mp-trow"><span class="mp-mono mp-dim">#' + esc(t.number) + '</span><span class="mp-grow mp-ell">' + esc(t.title) + "</span>" +
      (sz ? '<span class="mp-chip" style="background:#DBEAFE;color:#1E40AF">' + esc(sz) + "</span>" : "") + "</div>";
  }

  /* [M-Plan.html › m.plan-draft-ready] and [m.plan-draft-not-ready] */
  function draftHtml(card, rd) {
    var r = draftReadiness(card, rd), ts = card.tickets || [], t = sprintTitle(card.label);
    var est = hoursText(rd && rd.estimate_hours != null ? rd.estimate_hours : card.estimate_hours);
    var meta = '<span class="mp-dim">' + ts.length + " ticket" + (ts.length === 1 ? "" : "s") + (est ? " · " + est : "") + "</span>";
    var reasons = r.issues.length ? '<div class="mp-chips">' + r.issues.map(function (i) {
      return '<span class="mp-chip" style="background:#FEF2F2;color:#991B1B">✕ ' + esc(i) + "</span>"; }).join("") + "</div>" : "";
    if (r.state !== "ok") {
      return '<div data-ref="m.plan-draft-not-ready" class="mp-card" data-label="' + esc(card.label) + '">' +
        '<div class="mp-row mp-pad"><span class="mp-chip" style="background:#F4F4F5;color:#52525B">' + (r.state === "checking" ? "Checking" : "Unknown") + "</span><b>" + esc(t) + "</b>" + meta + "</div>" +
        '<div class="mp-pad mp-top"><button type="button" class="mp-btn mp-pri mp-full" data-action="run" data-label="' + esc(card.label) + '" disabled>▶ Run ' + esc(t) + "</button></div></div>";
    }
    if (r.canRun) {
      return '<div data-ref="m.plan-draft-ready" class="mp-card" data-label="' + esc(card.label) + '">' +
        '<div class="mp-row mp-pad"><span class="mp-chip" style="background:' + (r.overBudget ? "#FEF3C7;color:#92400E" : "#DCFCE7;color:#166534") + '">' + (r.overBudget ? "Over budget" : "Ready") + "</span><b>" + esc(t) + "</b>" + meta + "</div>" +
        reasons + ts.map(ticketRow).join("") +
        '<div class="mp-pad mp-top"><button type="button" class="mp-btn mp-pri mp-full" data-action="run" data-label="' + esc(card.label) + '"' + (r.overBudget ? ' data-over="1"' : "") + '>▶ Run ' + esc(t) + "</button></div>" + statusHtml(card.label, UI) + "</div>";
    }
    return '<div data-ref="m.plan-draft-not-ready" class="mp-card" data-label="' + esc(card.label) + '">' +
      '<div class="mp-row mp-pad"><span class="mp-chip" style="background:#FEF3C7;color:#92400E">Not ready</span><b>' + esc(t) + "</b>" + meta + "</div>" + reasons +
      '<div class="mp-row mp-pad"><button type="button" class="mp-btn mp-pri mp-grow" data-action="fix"' + (busy(card.label) ? " disabled" : "") + '>Fix readiness</button>' +
      '<button type="button" class="mp-btn" data-action="run" disabled>▶ Run</button></div>' + statusHtml(card.label, UI) + '</div>';
  }

  function draftsHtml(cards, rds) {
    if (!cards.length) return "";
    return '<section class="mp-sec"><div class="mp-h">DRAFTS · ' + cards.length + "</div>" + cards.map(function (c) { return draftHtml(c, rds ? rds[c.label] : undefined); }).join("") + "</section>";
  }

  /* [M-Plan.html › m.plan-retry] render-only; wired in #2943 */
  function retryHtml(cards) {
    if (!cards.length) return "";
    return '<section class="mp-sec"><div class="mp-h">NEEDS A RETRY</div>' + cards.map(function (c) {
      var bad = (c.tickets || []).filter(function (t) { return labelNames(t).indexOf("needs-rework") >= 0; });
      var sub = bad.slice(0, 2).map(function (t) { return "#" + esc(t.number); }).join(" · ");
      return '<div data-ref="m.plan-retry" class="mp-card" data-label="' + esc(c.label) + '"><div class="mp-row mp-pad"><div class="mp-grow"><b>' + esc(sprintTitle(c.label)) + "</b>" +
        '<span class="mp-dim"> · ' + bad.length + " failed</span>" + (sub ? '<div class="mp-sub">' + sub + "</div>" : "") + "</div>" +
        '<button type="button" class="mp-btn" data-action="retry"' + (busy(c.label) ? " disabled" : "") + '>Retry failed</button></div>' + statusHtml(c.label, UI) + '</div>';
    }).join("") + '<div class="mp-note">Reorder, backlog drag &amp; drop and sprint edits: desktop only</div></section>';
  }

  /* ---- write actions (#2943) ---- */
  var GENERIC = { 400: "That request was not accepted.", 404: "Not found.", 409: "That action conflicts with the current sprint state.",
    422: "That request was not accepted.", 429: "Too many requests, try again shortly.", 500: "The server hit an error. Try again.", 502: "The server could not reach GitHub. Try again.", 503: "The service is unavailable. Try again." };
  function detailText(d) {
    if (!d) return "";
    if (typeof d === "string") return d;
    if (Array.isArray(d)) return d.map(detailText).filter(Boolean).join("; ");
    if (typeof d === "object") return String(d.message || d.detail || "");
    return "";
  }
  /* Human-readable message for a failed Response (never a raw status code). */
  function httpMessage(status, body) {
    var t = detailText(body && body.detail);
    if (t && !/^\d{3}\b/.test(t) && t.length < 300) return t;
    return GENERIC[status] || "Something went wrong. Try again.";
  }
  function errText(e) {
    if (e && e.tokenError) return e.message;
    if (e && e.userMessage) return e.userMessage;
    return "Could not reach the server. Check your connection and try again.";
  }
  function apiError(r) {
    return r.json().catch(function () { return null; }).then(function (b) {
      var e = new Error("http"); e.status = r.status; e.userMessage = httpMessage(r.status, b); throw e;
    });
  }
  /* Parse SSE text into [{event, data}] frames. */
  function parseFrames(text) {
    return String(text || "").split(/\n\n+/).map(function (blk) {
      var ev = "message", data = [];
      blk.split("\n").forEach(function (l) {
        if (l.indexOf("event:") === 0) ev = l.slice(6).trim();
        else if (l.indexOf("data:") === 0) data.push(l.slice(5).trim());
      });
      if (!data.length) return null;
      var raw = data.join("\n"), v = raw;
      try { v = JSON.parse(raw); } catch (_) { /* plain text */ }
      return { event: ev, data: v };
    }).filter(Boolean);
  }
  function actions(win, getRepo, ui) {
    var tok = function () { return win.commanderMobileToken; };
    function write(url, body) {
      var init = { method: "POST", headers: { "Content-Type": "application/json" } };
      if (body !== undefined) init.body = JSON.stringify(body);
      var w = tok() ? tok().write : function (u, i) { return win.fetch(u, i); };
      return w(url, init);
    }
    function q(repo) { return "?project=" + encodeURIComponent(repo); }
    function jsonOrErr(r) { return r.ok ? r.json().catch(function () { return {}; }) : apiError(r); }
    function lab(l) { return encodeURIComponent(l); }

    function cadCall(label, repo, extra) {
      return write("/api/sprints/" + lab(label) + "/complete-after-dispatch", Object.assign({ project: repo }, extra));
    }
    /* Step 1: preview. Resolves {fallback:true} when the project has no recorded sprint PR (409). */
    function mergePreview(label) {
      var repo = getRepo();
      return cadCall(label, repo, { preview: true }).then(function (r) {
        if (r.status === 409) return { fallback: true };
        return jsonOrErr(r).then(function (b) { return { fallback: false, body: b }; });
      });
    }
    function previewText(res, label) {
      if (res.fallback) return "No sprint PR is recorded for " + sprintTitle(label) + ". Confirm to finish it and sign off its UAT tickets.";
      var b = res.body || {}, n = (b.uat_tickets || []).length, pr = b.sprint_pr && b.sprint_pr.number;
      return "Merge " + (pr ? "PR #" + pr + " " : "the sprint PR ") + "and sign off " + n + " UAT ticket" + (n === 1 ? "" : "s") + "?";
    }
    function failMsg(b) {
      var errs = (b && b.errors) || [];
      var t = errs.map(function (e) { return detailText(e); }).filter(Boolean).join("; ");
      return t || "The merge did not complete.";
    }
    /* Step 2: confirmed merge + sign off. */
    function mergeConfirmed(label, fallback) {
      var repo = getRepo();
      function viaFinish() {
        ui("Finishing " + sprintTitle(label) + "…");
        return write("/api/sprints/" + lab(label) + "/finish-bg" + q(repo), { confirmed: true, merge_pr: false }).then(jsonOrErr).then(function () {
          return watchFinish(label, repo);
        }).then(function () {
          ui("Signing off UAT tickets…");
          return write("/api/sprints/" + lab(label) + "/uat-signoff", { project: repo }).then(jsonOrErr);
        });
      }
      if (fallback) return viaFinish().then(function () { return "Signed off " + sprintTitle(label) + "."; });
      ui("Merging and signing off…");
      return cadCall(label, repo, { uat_signoff: true }).then(function (r) {
        if (r.status === 409) return viaFinish().then(function () { return "Signed off " + sprintTitle(label) + "."; });
        return jsonOrErr(r).then(function (b) {
          if (!b.ok) { var e = new Error("merge"); e.userMessage = failMsg(b); throw e; }
          return "Merged and signed off " + sprintTitle(label) + ".";
        });
      });
    }
    /* Progress from GET finish-stream (SSE snapshots) until done/error. */
    function watchFinish(label, repo) {
      return win.fetch("/api/sprints/" + lab(label) + "/finish-stream" + q(repo), tok() && tok().getToken() ? { headers: { Authorization: "Bearer " + tok().getToken() } } : undefined).then(function (r) {
        if (!r.ok) return apiError(r);
        return r.text();
      }).then(function (text) {
        var snaps = parseFrames(text).map(function (f) { return f.data; }).filter(function (d) { return d && d.status; });
        var last = snaps[snaps.length - 1];
        if (!last || last.status === "error") {
          var e = new Error("finish"); e.userMessage = detailText(last && last.error) || "Finishing the sprint failed."; throw e;
        }
        if (last.status !== "done") { var e2 = new Error("finish"); e2.userMessage = "Finishing the sprint did not complete."; throw e2; }
        if (last.current) ui(String(last.current));
      });
    }
    function fixReadiness(label) {
      var repo = getRepo();
      ui("Fixing readiness…");
      return write("/api/sprints/" + lab(label) + "/preflight-fix" + q(repo)).then(function (r) {
        if (!r.ok) return apiError(r);
        return r.text();
      }).then(function (text) {
        var frames = parseFrames(text), done = frames.filter(function (f) { return f.event === "done"; })[0];
        frames.filter(function (f) { return f.event === "log"; }).slice(-1).forEach(function (f) { ui(String(f.data)); });
        if (!done) { var e = new Error("fix"); e.userMessage = "Fixing readiness did not finish. Try again."; throw e; }
        var d = done.data || {}, errs = d.errors || [];
        if (errs.length) { var e2 = new Error("fix"); e2.userMessage = "Some tickets could not be fixed: " + errs.map(detailText).filter(Boolean).slice(0, 2).join("; "); throw e2; }
        return "Readiness updated.";
      });
    }
    function retryFailed(label) {
      var repo = getRepo();
      ui("Retrying failed tickets…");
      return write("/api/sprints/" + lab(label) + "/retry-child", { project: repo, tickets: [], mode: "ticket" }).then(jsonOrErr).then(function (b) {
        var n = (b.tickets || []).length;
        return "Moved " + n + " ticket" + (n === 1 ? "" : "s") + " to " + sprintTitle(b.child_label) + " (draft, ready to run).";
      });
    }
    return { mergePreview: mergePreview, previewText: previewText, mergeConfirmed: mergeConfirmed, fixReadiness: fixReadiness, retryFailed: retryFailed };
  }

  var UI = {};
  function busy(label) { return !!(UI[label] && UI[label].busy); }
  function statusHtml(label, ui) {
    var s = ui && ui[label];
    if (!s) return "";
    var h = '<div class="mp-pad mp-top mp-st' + (s.kind === "err" ? " mp-err" : "") + '" role="' + (s.kind === "err" ? "alert" : "status") + '" data-ref="m.plan-status">' + esc(s.text);
    if (s.confirm === "run") h += '<div class="mp-row" style="margin-top:8px"><button type="button" class="mp-btn mp-pri mp-grow" data-action="run-confirm" data-label="' + esc(label) + '">Run anyway</button>' +
      '<button type="button" class="mp-btn" data-action="merge-cancel" data-label="' + esc(label) + '">Cancel</button></div>';
    else if (s.confirm) h += '<div class="mp-row" style="margin-top:8px"><button type="button" class="mp-btn mp-pri mp-grow" data-action="merge-confirm" data-label="' + esc(label) + '">Confirm</button>' +
      '<button type="button" class="mp-btn" data-action="merge-cancel" data-label="' + esc(label) + '">Cancel</button></div>';
    return h + "</div>";
  }

  function bodyHtml(slug, status, board, rds) {
    var sec = (board && board.sections) || {};
    var out = runningHtml(runningFor(status, slug), slug) + mergeHtml(sec.ready_to_merge || [], board && board.summaries) +
      draftsHtml(sec.draft || [], rds) + retryHtml(sec.needs_rework || []);
    return out || '<div class="mp-empty">' + (board ? "Nothing planned yet" : "Loading…") + "</div>";
  }

  var CSS = ".mp-root{display:none}@media (max-width:767px){" +
    "body.mp-active>*:not(.ms-keep):not(.mds-toast):not(.mp-root){display:none!important}" +
    "body.mp-active .mp-root{display:flex;flex-direction:column;gap:14px;padding:0 16px 16px;box-sizing:border-box;width:100%;max-width:100vw;overflow-x:hidden;font:14px/1.4 Inter,system-ui,sans-serif;color:var(--text,#18181b)}" +
    ".mp-switch{display:flex;gap:6px;overflow-x:auto;margin:0 -16px;padding:0 16px}" +
    ".mp-proj{flex:none;display:inline-flex;align-items:center;gap:6px;min-height:44px;padding:0 14px;border-radius:999px;border:1px solid var(--border,#e4e4e7);background:var(--surface,#fff);font:600 13px Inter,system-ui,sans-serif;white-space:nowrap;color:var(--text,#18181b);cursor:pointer}" +
    ".mp-proj.on{background:#18181b;border-color:#18181b;color:#fff}.mp-sq{width:8px;height:8px;border-radius:2px}" +
    ".mp-body{display:flex;flex-direction:column;gap:16px}.mp-sec{display:flex;flex-direction:column;gap:8px}" +
    ".mp-h{font-size:12px;font-weight:700;letter-spacing:.04em;color:var(--text-sub,#52525b)}" +
    ".mp-card{display:block;box-sizing:border-box;background:var(--surface,#fff);border:1px solid var(--border,#e4e4e7);border-radius:14px;overflow:hidden;color:inherit;text-decoration:none}" +
    ".mp-row{display:flex;align-items:center;gap:8px;min-width:0}.mp-col{display:flex;flex-direction:column;gap:10px}.mp-grow{flex:1;min-width:0}.mp-right{margin-left:auto}" +
    ".mp-pad{padding:12px 14px;box-sizing:border-box}.mp-top{border-top:1px solid var(--border,#f0f0f2)}.mp-link{min-height:44px;padding:12px 14px}" +
    ".mp-dot{width:8px;height:8px;border-radius:50%;background:#2563eb;flex:none}" +
    ".mp-bar{flex:1;height:6px;background:var(--border,#e4e4e7);border-radius:3px;display:flex;overflow:hidden}.mp-bar i{display:block;height:100%}" +
    ".mp-mono{font-family:ui-monospace,Menlo,monospace;font-size:13px}.mp-dim,.mp-sub{font-size:12px;color:var(--text-sub,#71717a)}" +
    ".mp-chip{font-size:11px;font-weight:600;padding:3px 8px;border-radius:999px;white-space:nowrap}.mp-chips{display:flex;flex-wrap:wrap;gap:6px;padding:0 14px 10px}" +
    ".mp-trow{display:flex;align-items:center;gap:8px;padding:9px 14px;min-height:44px;box-sizing:border-box;border-top:1px solid var(--border,#f0f0f2);font-size:13px}" +
    ".mp-ell{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}" +
    ".mp-btn{display:inline-flex;align-items:center;justify-content:center;min-height:44px;min-width:44px;padding:0 14px;box-sizing:border-box;border:1px solid var(--border,#d4d4d8);border-radius:10px;background:var(--surface,#fff);color:var(--text,#18181b);font:600 14px Inter,system-ui,sans-serif;cursor:pointer}" +
    ".mp-pri{background:#18181b;border-color:#18181b;color:#fff}.mp-full{width:100%}.mp-btn[disabled]{opacity:.45}" +
    ".mp-st{font-size:13px}.mp-err{color:#B91C1C}.mp-note{font-size:12px;color:var(--text-sub,#71717a);text-align:center;padding:4px 0}" +
    ".mp-empty{padding:14px;border:1px dashed var(--border,#e4e4e7);border-radius:12px;text-align:center;color:var(--text-sub,#71717a);min-height:44px;box-sizing:border-box}}";

  function mount(doc, win) {
    var loc = win.location;
    var m = /^\/project\/([^/]+)/.exec(loc.pathname);
    var view = (new URLSearchParams(loc.search).get("view") || "").toLowerCase();
    var phone = false;
    try { phone = !!(win.matchMedia && win.matchMedia("(max-width:767px)").matches); } catch (_) { phone = false; }
    var bareMgmt = !view && phone && /^\/project\/[^/]+\/sprint-mgmt\/?$/.test(loc.pathname);
    if (!m || (view !== "plan" && view !== "board" && !bareMgmt)) return null;
    var cs = win.commanderStatus;
    var st = { slug: decodeURIComponent(m[1]), status: null, board: null, runKey: null, seq: 0, rd: {} };

    var style = doc.createElement("style");
    style.textContent = CSS;
    doc.head.appendChild(style);
    var host = doc.createElement("div");
    host.className = "mp-root";
    host.setAttribute("data-ref", "m.plan");
    host.innerHTML = '<div class="mp-sw"></div><div class="mp-body"></div>';
    doc.body.appendChild(host);
    doc.body.classList.add("mp-active");
    var sw = host.querySelector(".mp-sw"), body = host.querySelector(".mp-body");

    function paint() {
      sw.innerHTML = switcherHtml(projectChips(st.status, st.slug));
      body.innerHTML = bodyHtml(st.slug, st.status, st.board, st.rd);
    }
    function repoFor(slug) {
      var chips = projectChips(st.status, slug);
      var c = chips.filter(function (x) { return x.slug === slug; })[0] ||
        chips.filter(function (x) { return x.slug === st.slug; })[0];
      return c ? c.repo : slug;
    }
    /* The board needs the full owner/repo. Until the project list arrives it is unknown: wait,
     * and the status subscriber below asks again. */
    function loadBoard() {
      var repo = repoFor(st.slug);
      if (repo.indexOf("/") < 0) return Promise.resolve();
      var seq = ++st.seq, f = cs && cs.limitedFetch ? cs.limitedFetch : win.fetch.bind(win);
      return f("/api/board?project=" + encodeURIComponent(repo)).then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      }).then(function (b) { if (seq === st.seq) { st.board = b; st.boardRepo = repo; paint(); loadReadiness(b, repo, seq); } }).catch(function () { /* keep last good */ });
    }
    /* sprint_readiness per draft, from the same preflight endpoint desktop reads. */
    function loadReadiness(b, repo, seq) {
      var f = cs && cs.limitedFetch ? cs.limitedFetch : win.fetch.bind(win);
      (((b || {}).sections || {}).draft || []).forEach(function (c) {
        f("/api/sprints/" + encodeURIComponent(c.label) + "/preflight?project=" + encodeURIComponent(repo)).then(function (r) {
          if (!r.ok) throw new Error("HTTP " + r.status);
          return r.json();
        }).then(function (d) { return d && d.sprint_readiness ? d.sprint_readiness : false; }, function () { return false; })
          .then(function (rd) { if (seq === st.seq) { st.rd[c.label] = rd; paint(); } });
      });
    }
    var act = actions(win, function () { return repoFor(st.slug); }, function () {});
    function setUi(label, o) { if (o) UI[label] = o; else delete UI[label]; paint(); }
    function run(label, fn, refresh) {
      var ui = function (t) { setUi(label, { busy: true, text: t }); };
      act = actions(win, function () { return repoFor(st.slug); }, ui);
      setUi(label, { busy: true, text: "Working…" });
      return fn(act).then(function (msg) {
        setUi(label, { text: msg });
        return refresh === false ? null : loadBoard();
      }).catch(function (e) { setUi(label, { kind: "err", text: errText(e) }); });
    }
    function doMerge(label) {
      setUi(label, { busy: true, text: "Checking the sprint PR…" });
      return actions(win, function () { return repoFor(st.slug); }, function () {}).mergePreview(label).then(function (res) {
        var a = actions(win, function () { return repoFor(st.slug); }, function () {});
        st.pending = st.pending || {}; st.pending[label] = res;
        setUi(label, { text: a.previewText(res, label), confirm: true });
      }).catch(function (e) { setUi(label, { kind: "err", text: errText(e) }); });
    }
    paint();
    loadBoard();

    if (cs) {
      cs.subscribe(function (status) {
        st.status = status;
        var run = runningFor(status, st.slug), key = run ? run.label + ":" + run.status : "";
        var changed = st.runKey !== null && key !== st.runKey;
        st.runKey = key;
        paint();
        if (changed || !st.boardRepo) loadBoard(); // sprint started/finished: drafts and merge rows moved
      });
      if (cs.start) cs.start();
    }

    function switchTo(slug) {
      if (!slug || slug === st.slug) return;
      st.slug = slug; st.board = null; st.boardRepo = null; st.rd = {}; st.runKey = null;
      try { win.history.pushState({ slug: slug }, "", "/project/" + encodeURIComponent(slug) + "/sprint-mgmt?view=plan"); } catch (_) { /* no history */ }
      ["plan", "create"].forEach(function (t) {
        var a = doc.querySelector('.ms-bar [data-tab="' + t + '"]');
        if (a) a.setAttribute("href", "/project/" + encodeURIComponent(slug) + (t === "plan" ? "/sprint-mgmt?view=plan" : "/bulk-create"));
      });
      paint();
      loadBoard();
    }

    host.addEventListener("click", function (ev) {
      var t = ev.target.closest && ev.target.closest("[data-slug],[data-action]");
      if (!t) return;
      if (t.hasAttribute("data-slug")) { switchTo(t.getAttribute("data-slug")); return; }
      if ((t.getAttribute("data-action") === "run" || t.getAttribute("data-action") === "run-confirm") && !t.disabled) {
        var label = t.getAttribute("data-label");
        if (t.getAttribute("data-action") === "run" && t.getAttribute("data-over") === "1") {
          var rdo = st.rd[label], bt = ((rdo && rdo.checks) || []).filter(function (c) { return c.key === "budget"; })[0];
          setUi(label, { text: (bt && bt.text ? bt.text : "Over budget") + ". Run it anyway?", confirm: "run" });
          return;
        }
        if (t.getAttribute("data-action") === "run-confirm") setUi(label, null);
        var card = (((st.board || {}).sections || {}).draft || []).filter(function (c) { return c.label === label; })[0] || null;
        var ctx = { sprint: label, repo: repoFor(st.slug), tickets: card ? (card.tickets || []).map(function (x) { return x.number; }) : [] };
        if (win.commanderDispatchSheet && win.commanderDispatchSheet.open) win.commanderDispatchSheet.open(ctx);
        doc.dispatchEvent(new win.CustomEvent("commander:open-dispatch", { detail: ctx }));
        return;
      }
      var a = t.getAttribute("data-action"), lb = t.getAttribute("data-label") || "";
      if (!lb && t.closest) { var host2 = t.closest("[data-label]"); lb = host2 ? host2.getAttribute("data-label") : ""; }
      if (!lb || t.disabled) return;
      if (a === "merge" || a === "preview") doMerge(lb);
      else if (a === "merge-cancel") setUi(lb, null);
      else if (a === "merge-confirm") { var pend = (st.pending || {})[lb]; run(lb, function (x) { return x.mergeConfirmed(lb, !!(pend && pend.fallback)); }); }
      else if (a === "fix") run(lb, function (x) { return x.fixReadiness(lb); });
      else if (a === "retry") run(lb, function (x) { return x.retryFailed(lb); });
    });
    return host;
  }

  var api = { draftReadiness: draftReadiness, projectChips: projectChips, runningFor: runningFor, switcherHtml: switcherHtml,
    runningHtml: runningHtml, mergeHtml: mergeHtml, draftHtml: draftHtml, draftsHtml: draftsHtml, retryHtml: retryHtml,
    bodyHtml: bodyHtml, mount: mount, actions: actions, httpMessage: httpMessage, parseFrames: parseFrames, statusHtml: statusHtml, CSS: CSS };
  if (typeof window !== "undefined" && typeof document !== "undefined" && document.querySelector) {
    window.commanderMobilePlan = api;
    var go = function () { mount(document, window); };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", go); else go();
  }
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
