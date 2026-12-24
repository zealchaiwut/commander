/* Mobile Dispatch bottom sheet (issue #2938), design ref: M-Dispatch.html. Mobile only (<768px).
 * Opened by mobile-plan.js via window.commanderDispatchSheet.open({sprint, repo, tickets}).
 *   m.dispatch-sheet  m.dispatch-preflight  m.dispatch-mode  m.dispatch-signoff  m.dispatch-confirm
 * Preflight: one GET /api/sprints/{label}/preflight on open (server data, no timer).
 * ICA slots + usage line: read from the shared status poller (window.commanderStatus) via subscribe;
 * no separate poll loop. Dispatch posts {mode, signoff} to POST /api/sprints/{label}/dispatch; the server
 * answers 200 either "started" or "queued" (+ queued_after). Raw HTTP codes are never shown to the user. */
(function () {
  "use strict";

  var FOCUSABLE = 'a[href],button:not([disabled]),input:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';
  var GENERIC_ERR = "Could not start the sprint. Please try again.";

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function sprintNum(label) { var m = /(\d+(?:\.\d+)?)$/.exec(label || ""); return m ? m[1] : String(label || ""); }
  function buildBody(repo, mode, signoff, merge) {
    return { all: true, repo: repo, mode: mode === "once" ? "once" : "overnight", merge: merge !== false, signoff: merge !== false && !!signoff, started_by: "ui" };
  }
  /* Never surface HTTP codes / raw status text: keep only server detail that reads like a sentence. */
  function humanError(detail) {
    var d = typeof detail === "string" ? detail : detail && detail.error ? detail.error : "";
    d = String(d || "").trim();
    if (!d || /\b(40\d|50\d)\b|HTTP|conflict|traceback|^\{|^</i.test(d)) return GENERIC_ERR;
    return d.length > 160 ? GENERIC_ERR : d;
  }
  function queuedText(res) {
    var after = res && (res.queued_after || res.running_label);
    return "Queued after Sprint " + sprintNum(after);
  }
  function resultMessage(res, sprint) {
    return res && res.status === "queued" ? queuedText(res) : "Sprint " + sprintNum(sprint) + " started";
  }
  /* ICA line from status.ica_slots + status.usage; null parts are omitted. */
  function slotsLine(status) {
    var parts = [], s = status && status.ica_slots, u = status && status.usage && status.usage.providers;
    if (s && s.provider === "ica" && s.cap) {
      var free = Math.max(0, Number(s.cap) - ((s.in_use || []).length));
      parts.push("ICA · " + free + " of " + s.cap + " slots free");
    }
    var sub = u && u.subscription;
    if (sub && typeof sub.pct === "number") parts.push("Subscription " + Math.round(sub.pct) + "%");
    return parts;
  }
  /* Preflight rows from the server's sprint_readiness checks + running notice. */
  function preflightRows(pf, runningLabel, sprint) {
    var rows = [], checks = (pf && pf.sprint_readiness && pf.sprint_readiness.checks) || [];
    checks.forEach(function (c) { rows.push({ ok: !!c.ok, text: c.text }); });
    if (pf && pf.cycle && pf.cycle.length) rows.push({ ok: false, text: "Dependency cycle between tickets" });
    if (runningLabel && runningLabel !== sprint) rows.push({ ok: false, text: "Sprint " + sprintNum(runningLabel) + " is still running: this one queues after it" });
    return rows;
  }
  function headerMeta(pf, ctx) {
    var r = pf && pf.sprint_readiness, n = r ? r.ticket_count : (ctx.tickets || []).length;
    var mins = r && r.estimate_minutes ? " · ~" + (r.estimate_minutes >= 60 ? Math.round(r.estimate_minutes / 6) / 10 + "h" : r.estimate_minutes + "m") : "";
    return n + " ticket" + (n === 1 ? "" : "s") + mins + " · branch sprint/" + ctx.sprint;
  }

  /* Autopilot (#3030): this sprint first, then the project's other ready sprints, in preview order. */
  function apSprints(ctx, preview) {
    var q = ((preview && preview.queues) || []).filter(function (x) { return x.project === ctx.repo; })[0];
    var rest = ((q && q.sprints) || []).filter(function (s) { return s.readiness === "ready" && s.label !== ctx.sprint; })
      .map(function (s) { return s.label; });
    return [ctx.sprint].concat(rest);
  }
  function apBody(ctx, preview, st) {
    var body = { projects: [{ project: ctx.repo, sprints: apSprints(ctx, preview) }], policy: {} };
    if (st && st.ap && st.ap.defaults) body.policy = { stop_at: st.ap.defaults.stop_at };
    return body;
  }
  function apStartLabel(n) { return "Start autopilot · " + n + " sprint" + (n === 1 ? "" : "s"); }
  function apQueueHtml(ctx, st) {
    var ap = st.ap, d = ap.defaults || {}, labels = apSprints(ctx, ap.preview), est = {};
    var lane = ap.preview && ap.preview.est_lanes && ap.preview.est_lanes[ctx.repo];
    (lane || []).forEach(function (l) { est[l.sprint] = Math.max(1, Math.round((Date.parse(l.end) - Date.parse(l.start)) / 60000)); });
    var rows = labels.map(function (l, i) {
      var m = est[l], t = m ? (m >= 60 ? Math.floor(m / 60) + "h " + (m % 60 ? m % 60 + "m" : "") : m + "m") : "";
      return '<div class="mds-q"><span class="mds-mono mds-dim">' + (i + 1) + "</span><b>Sprint " + esc(sprintNum(l)) + "</b>" +
        (t ? '<span class="mds-qr">~' + esc(t.trim()) + "</span>" : "") + "</div>";
    }).join("");
    var fixer = !d.repairs || d.repairs.L3_fixer !== false;
    return '<div data-ref="ap.m-queue" class="mds-apq"><div class="mds-aph">Tonight\'s queue</div>' + rows +
      '<div class="mds-q mds-dim2"><span class="mds-grow">Stop at</span><b class="mds-mono">' + esc(d.stop_at || "07:00") +
      '</b><span style="margin-left:12px">Fixer</span><b>' + (fixer ? "on" : "off") + "</b></div></div>" +
      '<div class="mds-note">Other projects: add them from desktop "Run overnight"</div>';
  }

  function sheetHtml(ctx, st) {
    var rows = preflightRows(st.pf, st.running, ctx.sprint), line = slotsLine(st.status);
    var pre = st.pf ? rows.map(function (r) {
      return '<div class="mds-chk"><span class="' + (r.ok ? "mds-ok" : "mds-warn") + '">' + (r.ok ? "✓" : "!") + "</span>" + esc(r.text) + "</div>";
    }).join("") : '<div class="mds-chk mds-dim">Checking sprint…</div>';
    var queued = !!(st.running && st.running !== ctx.sprint);
    return '<div class="mds-scrim" data-ref="m.dispatch-scrim" aria-hidden="true"></div>' +
      '<section data-ref="m.dispatch-sheet" class="mds-sheet" role="dialog" aria-modal="true" aria-label="Run Sprint ' + esc(sprintNum(ctx.sprint)) + '">' +
      '<div class="mds-handle"></div>' +
      '<div class="mds-row"><div class="mds-grow"><div class="mds-dim">Commander</div><h2 class="mds-h">Run Sprint ' + esc(sprintNum(ctx.sprint)) + '</h2>' +
      '<div class="mds-meta">' + esc(headerMeta(st.pf, ctx)) + '</div></div>' +
      '<button type="button" class="mds-x" data-act="close" aria-label="Close"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg></button></div>' +
      '<div data-ref="m.dispatch-preflight" class="mds-pre">' + pre + '</div>' +
      '<fieldset data-ref="m.dispatch-mode" class="mds-mode"><legend class="mds-lbl">HOW TO RUN</legend>' +
      '<label class="mds-opt' + (st.mode === "overnight" ? " on" : "") + '"><input type="radio" name="mds-mode" value="overnight"' + (st.mode === "overnight" ? " checked" : "") + '><span><b>Overnight</b><br><span class="mds-dim2">Retry failures as child sprints (max 2)</span></span></label>' +
      '<label class="mds-opt' + (st.mode === "once" ? " on" : "") + '"><input type="radio" name="mds-mode" value="once"' + (st.mode === "once" ? " checked" : "") + '><span><b>Run once</b><br><span class="mds-dim2">Stop and wait for me if a ticket fails</span></span></label></fieldset>' +
      '<label data-ref="m.dispatch-merge" class="mds-sign"><span class="mds-grow"><b>Merge into develop when green</b><br><span class="mds-dim2">Never merges to master</span></span>' +
      '<input type="checkbox" role="switch" name="mds-merge"' + (st.merge ? " checked" : "") + '></label>' +
      '<label data-ref="m.dispatch-signoff" class="mds-sign"><span class="mds-grow"><b>Also sign off UAT without me</b><br><span class="mds-dim2">Closes UAT tickets nobody looked at</span></span>' +
      '<input type="checkbox" role="switch" name="mds-signoff"' + (st.signoff ? " checked" : "") + (st.merge ? "" : " disabled") + '></label>' +
      '<label data-ref="ap.m-checkbox" class="mds-apc"><input type="checkbox" name="mds-autopilot"' + (st.autopilot ? " checked" : "") + '><span class="mds-grow"><b>Autopilot (overnight)</b><br><span class="mds-dim2">Keep going after this sprint: repair small failures, merge green sprints into develop. Sign-off stays with you.</span></span></label>' +
      '<div data-slot="ap">' + (st.autopilot && st.ap ? apQueueHtml(ctx, st) : "") + '</div>' +
      '<div class="mds-slots" data-ref="m.dispatch-slots">' + line.map(esc).join(" <span>·</span> ") + '</div>' +
      '<div class="mds-err" role="alert" hidden></div>' +
      '<button type="button" data-ref="m.dispatch-confirm" class="mds-btn mds-pri" data-act="dispatch">' + (st.autopilot ? esc(apStartLabel(apSprints(ctx, st.ap && st.ap.preview).length)) : (queued ? "Queue" : "Run") + " Sprint " + esc(sprintNum(ctx.sprint))) + '</button></section>';
  }

  var CSS = ".mds-root{display:none}@media (max-width:767px){" +
    ".mds-root{display:block;position:fixed;inset:0;z-index:2000;font:14px/1.4 Inter,system-ui,sans-serif;color:#18181b}.mds-root[hidden]{display:none}" +
    ".mds-scrim{position:absolute;inset:0;background:rgba(24,24,27,.45)}" +
    ".mds-sheet{position:absolute;left:0;right:0;bottom:0;max-height:92vh;overflow-y:auto;background:#fff;border-radius:20px 20px 0 0;padding:8px 16px calc(30px + env(safe-area-inset-bottom,0px));display:flex;flex-direction:column;gap:14px;box-sizing:border-box}" +
    ".mds-handle{width:40px;height:5px;border-radius:3px;background:#d4d4d8;margin:0 auto 4px}" +
    ".mds-row{display:flex;align-items:flex-start;gap:8px;min-width:0}.mds-grow{flex:1;min-width:0}" +
    ".mds-h{margin:2px 0 0;font-size:19px}.mds-dim{color:#71717a;font-size:12px}.mds-dim2{font-size:13px;color:#52525b}.mds-meta{font-size:13px;color:#52525b;margin-top:4px}" +
    ".mds-x{width:44px;height:44px;margin:-6px -10px 0 0;display:grid;place-items:center;color:#52525b;background:none;border:0;cursor:pointer}" +
    ".mds-pre{background:#fafafa;border:1px solid #f0f0f2;border-radius:12px;padding:10px 14px}.mds-chk{display:flex;align-items:center;gap:8px;font-size:13px;padding:3px 0}" +
    ".mds-ok{color:#15803d;font-weight:700}.mds-warn{color:#b45309;font-weight:700}" +
    ".mds-lbl{font-size:12px;font-weight:700;color:#52525b;letter-spacing:.04em;padding:0}" +
    ".mds-mode{border:0;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}.mds-mode legend{margin-bottom:8px}" +
    ".mds-opt{display:flex;gap:12px;align-items:flex-start;padding:12px 14px;border:1px solid #e4e4e7;border-radius:12px;cursor:pointer;min-height:44px;box-sizing:border-box}" +
    ".mds-opt.on{border-color:#18181b;box-shadow:inset 0 0 0 1px #18181b}.mds-opt input{margin:3px 0 0;width:18px;height:18px}" +
    ".mds-sign{display:flex;align-items:center;gap:12px;min-height:44px}.mds-sign input{width:44px;height:26px;accent-color:#18181b}" +
    ".mds-slots{font-size:12px;color:#52525b;display:flex;gap:10px;justify-content:center;min-height:16px}" +
    ".mds-btn{font:600 15px Inter,system-ui,sans-serif;min-height:48px;padding:0 14px;border-radius:12px;border:1px solid #d4d4d8;background:#fff;color:#18181b;cursor:pointer;box-sizing:border-box}" +
    ".mds-pri{background:#18181b;border-color:#18181b;color:#fff}.mds-btn[disabled]{opacity:.5}" +
    ".mds-apc{display:flex;gap:12px;align-items:flex-start;border:2px solid #4338ca;background:#eef2ff;border-radius:14px;padding:14px;cursor:pointer}.mds-apc input{width:22px;height:22px;margin:1px 0 0;accent-color:#4338ca}" +
    ".mds-apq{border:1px solid #e0e7ff;border-radius:12px;overflow:hidden}.mds-aph{padding:10px 12px;font-size:12px;font-weight:700;color:#3730a3;background:#eef2ff}" +
    ".mds-q{display:flex;align-items:center;gap:10px;padding:10px 12px;border-top:1px solid #e0e7ff;font-size:13px}.mds-qr{margin-left:auto;color:#52525b}.mds-mono{font-family:ui-monospace,Menlo,monospace}.mds-note{font-size:12px;color:#52525b;text-align:center}" +
    ".mds-err{color:#b91c1c;font-size:13px}.mds-err[hidden]{display:none}" +
    ".mds-toast{position:fixed;left:16px;right:16px;bottom:calc(24px + env(safe-area-inset-bottom,0px));z-index:2200;background:#18181b;color:#fff;border-radius:12px;padding:12px 14px;font:600 14px Inter,system-ui,sans-serif;text-align:center}}" +
    "body.mds-lock{overflow:hidden}";

  function create(win, doc) {
    var st = null, root = null, opener = null, styled = false, unsub = null, prevOverflow = "", seq = 0;
    var cs = function () { return win.commanderStatus; };
    function isMobile() { return !win.matchMedia || win.matchMedia("(max-width:767px)").matches; }
    function q(sel) { return root && root.querySelector(sel); }
    function items() { return root ? Array.prototype.slice.call(root.querySelectorAll(FOCUSABLE)) : []; }
    function setErr(msg) { var e = q(".mds-err"); if (e) { e.textContent = msg || ""; e.hidden = !msg; } }
    function readForm() {
      var c = q('input[name="mds-mode"]:checked'); if (c) st.mode = c.value;
      var m = q('input[name="mds-merge"]'); if (m) st.merge = !!m.checked;
      var s = q('input[name="mds-signoff"]'); if (s) { if (!st.merge) s.checked = false; s.disabled = !st.merge; st.signoff = !!s.checked; }
      var a = q('input[name="mds-autopilot"]'); if (a) st.autopilot = !!a.checked;
    }
    function jget(url) { return win.fetch(url).then(function (r) { if (!r.ok) throw new Error("x"); return r.json(); }); }
    function paintAp() {
      if (!root) return;
      var slot = q('[data-slot="ap"]'); if (slot) slot.innerHTML = st.autopilot && st.ap ? apQueueHtml(st.ctx, st) : "";
      var b = q('[data-act="dispatch"]');
      if (b && !st.pending) b.textContent = st.autopilot ? apStartLabel(apSprints(st.ctx, st.ap && st.ap.preview).length)
        : (st.running && st.running !== st.ctx.sprint ? "Queue" : "Run") + " Sprint " + sprintNum(st.ctx.sprint);
    }
    /* Queue data is fetched only once the box is checked (server preview + defaults, no timer). */
    function loadAp() {
      if (st.ap) return paintAp();
      var ap = st.ap = { defaults: null, preview: null }, c = st.ctx;
      Promise.all([
        jget("/api/autopilot/defaults").catch(function () { return {}; }),
        win.fetch("/api/autopilot/preview", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ projects: [{ project: c.repo, sprints: "all_ready" }], policy: {} }) })
          .then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; })
      ]).then(function (res) { if (st && st.ap === ap) { ap.defaults = res[0]; ap.preview = res[1]; paintAp(); } });
      paintAp();
    }
    function runningFrom(status, repo) {
      var ps = (status && status.projects) || [];
      for (var i = 0; i < ps.length; i++) if (ps[i].project === repo && ps[i].running) return ps[i].running.label || null;
      return null;
    }
    /* Update only the live parts so form state (focus, radios) is untouched. */
    function paintLive() {
      if (!root) return;
      var sl = q(".mds-slots"); if (sl) sl.innerHTML = slotsLine(st.status).map(esc).join(" <span>·</span> ");
      var pr = q(".mds-pre");
      if (pr && st.pf) pr.innerHTML = preflightRows(st.pf, st.running, st.ctx.sprint).map(function (r) {
        return '<div class="mds-chk"><span class="' + (r.ok ? "mds-ok" : "mds-warn") + '">' + (r.ok ? "✓" : "!") + "</span>" + esc(r.text) + "</div>";
      }).join("");
      var b = q('[data-act="dispatch"]');
      if (b && !st.pending && !st.autopilot) b.textContent = (st.running && st.running !== st.ctx.sprint ? "Queue" : "Run") + " Sprint " + sprintNum(st.ctx.sprint);
    }
    function onStatus(status) {
      if (!st) return;
      st.status = status; st.running = runningFrom(status, st.ctx.repo); paintLive();
    }
    function toast(msg) {
      var t = doc.createElement("div"); t.className = "mds-toast"; t.setAttribute("role", "status"); t.textContent = msg;
      if (!doc.getElementById("mds-style")) { var s = doc.createElement("style"); s.id = "mds-style"; s.textContent = CSS; doc.head.appendChild(s); }
      doc.body.appendChild(t);
      win.setTimeout(function () { if (t.parentNode) t.parentNode.removeChild(t); }, 4000);
    }
    function loadPreflight() {
      var my = ++seq, f = cs() && cs().limitedFetch ? cs().limitedFetch : win.fetch.bind(win);
      return f("/api/sprints/" + encodeURIComponent(st.ctx.sprint) + "/preflight?project=" + encodeURIComponent(st.ctx.repo))
        .then(function (r) { if (!r.ok) throw new Error("x"); return r.json(); })
        .then(function (pf) { if (st && my === seq) { st.pf = pf; paintLive(); var m = q(".mds-meta"); if (m) m.textContent = headerMeta(pf, st.ctx); } })
        .catch(function () { if (st && my === seq) { st.pf = {}; paintLive(); } });
    }
    function close() {
      if (!root) return;
      doc.removeEventListener("keydown", onKey, true);
      if (unsub) { try { unsub(); } catch (e) { /* ignore */ } unsub = null; }
      root.remove ? root.remove() : root.parentNode && root.parentNode.removeChild(root);
      root = null; st = null;
      doc.body.classList.remove("mds-lock"); doc.body.style.overflow = prevOverflow;
      var o = opener; opener = null; if (o && o.focus) o.focus();
    }
    function onKey(ev) {
      if (!root) return;
      if (ev.key === "Escape") { ev.preventDefault(); close(); return; }
      if (ev.key !== "Tab") return;
      var f = items(); if (!f.length) return;
      var i = f.indexOf(doc.activeElement), last = f.length - 1;
      if (i === -1 || (ev.shiftKey && i === 0) || (!ev.shiftKey && i === last)) { ev.preventDefault(); f[ev.shiftKey ? last : 0].focus(); }
    }
    function submit() {
      if (!st || st.pending) return Promise.resolve(false);
      readForm(); setErr(""); st.pending = true;
      var b = q('[data-act="dispatch"]'); if (b) b.disabled = true;
      var c = st.ctx, w = win.commanderMobileToken ? win.commanderMobileToken.write : win.fetch.bind(win);
      var ap = st.autopilot, apN = ap ? apSprints(c, st.ap && st.ap.preview).length : 0;
      return w(ap ? "/api/autopilot" : "/api/sprints/" + encodeURIComponent(c.sprint) + "/dispatch", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(ap ? apBody(c, st.ap && st.ap.preview, st) : buildBody(c.repo, st.mode, st.signoff, st.merge))
      }).then(function (r) {
        return r.json().then(function (j) { return j; }, function () { return null; }).then(function (j) {
          if (!r.ok) throw new Error(humanError(j && j.detail));
          return j;
        });
      }).then(function (res) {
        var msg = ap ? "Autopilot started · " + apN + " sprint" + (apN === 1 ? "" : "s") : resultMessage(res, c.sprint);
        try { if (cs() && cs().refresh) cs().refresh(); } catch (e) { /* poller catches up */ }
        close(); toast(msg); return true;
      }).catch(function (e) {
        if (!st) return false;
        st.pending = false; var b2 = q('[data-act="dispatch"]'); if (b2) b2.disabled = false;
        setErr(humanError(e && e.message));
        return false;
      });
    }
    function open(ctx) {
      if (!ctx || !ctx.sprint || !isMobile()) return null;
      if (root) close();
      if (!styled) { var s = doc.createElement("style"); s.id = "mds-style"; s.textContent = CSS; doc.head.appendChild(s); styled = true; }
      var status = cs() && cs().getLatest ? cs().getLatest() : null;
      st = { ctx: ctx, mode: "overnight", merge: true, signoff: false, autopilot: false, ap: null, pending: false, pf: null, status: status, running: runningFrom(status, ctx.repo) };
      opener = doc.activeElement;
      root = doc.createElement("div"); root.className = "mds-root ms-keep"; root.setAttribute("data-ref", "m.dispatch");
      root.innerHTML = sheetHtml(ctx, st);
      doc.body.appendChild(root);
      prevOverflow = doc.body.style.overflow; doc.body.style.overflow = "hidden"; doc.body.classList.add("mds-lock");
      doc.addEventListener("keydown", onKey, true);
      root.addEventListener("click", function (ev) {
        var t = ev.target.closest && ev.target.closest("[data-act],[data-ref='m.dispatch-scrim']");
        if (!t) return;
        var a = t.getAttribute("data-act");
        if (a === "close" || t.getAttribute("data-ref") === "m.dispatch-scrim") close(); else if (a === "dispatch") submit();
      });
      root.addEventListener("change", function (ev) {
        if (ev.target && ev.target.name === "mds-mode") {
          readForm();
          Array.prototype.forEach.call(root.querySelectorAll(".mds-opt"), function (l) { var i = l.querySelector("input"); l.classList.toggle("on", !!(i && i.checked)); });
        } else if (ev.target && ev.target.name === "mds-autopilot") { readForm(); if (st.autopilot) loadAp(); else paintAp(); }
        else readForm();
      });
      if (cs() && cs().subscribe) { unsub = cs().subscribe(onStatus); if (cs().start) cs().start(); }
      loadPreflight();
      var first = q('input[name="mds-mode"]:checked'); if (first && first.focus) first.focus();
      return root;
    }
    return { open: open, close: close, submit: submit, state: function () { return st; } };
  }

  var api = { create: create, buildBody: buildBody, humanError: humanError, queuedText: queuedText, resultMessage: resultMessage,
    slotsLine: slotsLine, apSprints: apSprints, apBody: apBody, apStartLabel: apStartLabel, preflightRows: preflightRows, sheetHtml: sheetHtml, CSS: CSS };
  if (typeof window !== "undefined" && typeof document !== "undefined" && document.querySelector) {
    window.commanderDispatchSheet = create(window, document);
  }
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
