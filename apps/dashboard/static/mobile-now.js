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
  var ACTIONS = { failed: "Retry", merge: "Finish", not_ready: "Fix", parked: "Open", uat: "Sign off" };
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
        var want = type === "failed" ? "retry" : type === "merge" ? "finish" : type === "parked" ? "open_night" : type === "uat" ? "sign_off" : "fix_readiness";
        var act = acts.filter(function (a) { return a.type === want; })[0] || null;
        return { row: r, type: type, label: ACTIONS[type], action: act };
      });
  }

  /* 822 -> "13m 42s"; 45 -> "45s"; 3700 -> "1h 1m". */
  function fmtDur(sec) {
    var n = Math.max(0, Math.floor(Number(sec)));
    if (!isFinite(n)) return "";
    var h = Math.floor(n / 3600), m = Math.floor((n % 3600) / 60), s = n % 60;
    if (h) return h + "h " + m + "m";
    return m ? m + "m " + s + "s" : s + "s";
  }

  function hhmm(iso) {
    var d = new Date(iso);
    if (!iso || isNaN(d.getTime())) return "";
    return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
  }
  /* ap.m-card (#3030): shown only while an autopilot run is active. */
  function autopilotHtml(ap) {
    if (!ap || !ap.active) return "";
    var until = hhmm(ap.stop_at), ends = hhmm(ap.est_end), paused = ap.status === "paused", stopping = ap.status === "stopping";
    var rows = (ap.projects || []).map(function (p) {
      var pct = p.total ? Math.round(p.done * 100 / p.total) : 0;
      return "<span>" + esc(nameOf(p.project)) + '</span><div class="mn-ap-bar"><i style="width:' + pct + '%"></i></div><span class="mn-mono">' +
        p.done + "/" + p.total + (p.total && p.done >= p.total ? " ✓" : "") + "</span>";
    }).join("");
    var cur = ap.current, n = Number(ap.repairs) || 0, k = Number(ap.parked) || 0;
    var now = cur ? "Now: " + esc(nameOf(cur.project)) + " " + esc(cur.sprint) + " · " + esc(cur.step) : esc(ap.status || "running");
    var dis = stopping ? " disabled" : "";
    return '<section class="mn-ap" data-ref="ap.m-card" data-id="' + esc(ap.autopilot_id) + '">' +
      '<div class="mn-row"><b>Autopilot</b><span class="mn-ap-until">' + (until ? "until " + until : "") + (ends ? " · ends ~" + ends : "") + "</span></div>" +
      '<div class="mn-ap-grid">' + rows + "</div>" +
      '<div class="mn-ap-line">' + now + "<br>" + n + " repair" + (n === 1 ? "" : "s") + " · " + k + " ticket" + (k === 1 ? "" : "s") + " parked" +
      (stopping ? " · stopping after current step" : paused ? " · paused" : "") + "</div>" +
      '<div class="mn-row"><a class="mn-ap-btn mn-ap-open" href="/autopilot/' + encodeURIComponent(ap.autopilot_id) + '">Open night</a>' +
      '<button type="button" class="mn-ap-btn" data-ap="' + (paused ? "resume" : "pause") + '"' + dis + ">" + (paused ? "Resume" : "Pause") + "</button>" +
      '<button type="button" class="mn-ap-btn mn-ap-stop" data-ap="stop-ask"' + dis + ">Stop</button></div>" +
      '<div class="mn-ap-confirm" data-ref="ap.m-stop-confirm" role="alertdialog" hidden><div>Finish the current step, then stop?</div>' +
      '<div class="mn-row"><button type="button" class="mn-ap-btn" data-ap="stop-cancel">Keep running</button>' +
      '<button type="button" class="mn-ap-btn mn-ap-stop" data-ap="stop">Stop autopilot</button></div></div>' +
      '<div class="mn-err" role="alert" hidden></div></section>';
  }

  function runningHtml(it) {
    var r = it.run, total = r.total || (r.done + r.failed + r.running + r.queued) || 0;
    var pct = function (n) { return total ? Math.round((n || 0) * 100 / total) : 0; };
    var line = r.current_issue != null
      ? '<span class="mn-mono">#' + esc(r.current_issue) + "</span> " + esc(r.current_step || "") + (r.step_elapsed != null && r.step_elapsed !== "" ? " · " + esc(fmtDur(r.step_elapsed)) : "")
      : esc(r.status || "");
    return '<a class="mn-card mn-run" href="/project/' + encodeURIComponent(slugOf(it.repo)) + '/sprint-mgmt?view=run" data-repo="' + esc(it.repo) + '">' +
      '<div class="mn-row"><span class="mn-dot" style="background:' + colorOf(it.repo) + '"></span><b>' + esc(nameOf(it.repo)) + "</b>" +
      '<span class="mn-sub">Sprint ' + esc(sprintNum(r.label)) + "</span></div>" +
      '<div class="mn-row" style="margin-top:10px"><div class="mn-bar"><i style="width:' + pct(r.done) + '%;background:#16A34A"></i><i style="width:' + pct(r.failed) +
      '%;background:#DC2626"></i><i style="width:' + pct((r.running || 0) + 0) + '%;background:#2563EB"></i></div><span class="mn-mono">' + (r.done || 0) + "/" + total + "</span></div>" +
      '<div class="mn-line">' + line + (r.failed ? ' · <span style="color:#991B1B">' + r.failed + " failed</span>" : "") + "</div></a>";
  }

  function needsHtml(n) {
    var r = n.row, what = r.ticket != null ? '<span class="mn-mono">#' + esc(r.ticket) + "</span> " + esc(r.title || "") : esc(r.sprint || r.title || "");
    var meta = [r.project, r.reason].filter(Boolean).join(" · ");
    var chip = { failed: "background:#FEE2E2;color:#991B1B", merge: "background:#DCFCE7;color:#166534", not_ready: "background:#FEF3C7;color:#92400E", parked: "background:#FEF3C7;color:#92400E", uat: "background:#DBEAFE;color:#1E40AF" }[n.type];
    return '<div class="mn-need" data-id="' + esc(r.id) + '" data-type="' + esc(n.type) + '"><div class="mn-row" style="padding:10px 14px">' +
      '<span class="mn-chip" style="' + chip + '">' + esc(r.type === "merge" ? "Merge" : r.type === "failed" ? "Failed" : r.type === "parked" ? "Parked" : r.type === "uat" ? "UAT" : "Not ready") + "</span>" +
      '<div class="mn-grow"><div class="mn-what">' + what + '</div><div class="mn-meta">' + esc(meta) + "</div></div>" +
      '<button type="button" class="mn-btn" data-action="' + esc(n.label.toLowerCase()) + '">' + esc(n.label) + "</button></div>" +
      '<div class="mn-err" role="alert" hidden></div><div class="mn-confirm" role="alertdialog" hidden></div></div>';
  }

  function idleHtml(it) {
    return '<div class="mn-card mn-idle"><span class="mn-dot" style="background:' + colorOf(it.repo) + '"></span><b class="mn-grow">' + esc(nameOf(it.repo)) +
      '</b><a class="mn-btn" href="/project/' + encodeURIComponent(slugOf(it.repo)) + '/sprint-mgmt?view=plan">Plan</a></div>';
  }

  function setHtml(el, html) { if (el.innerHTML !== html) el.innerHTML = html; } // no-op when unchanged: no flash on refresh

  /* No-channel warning (#3088): shown until ntfy or Web Push is set. */
  function warnEl(doc) {
    var w = doc.createElement("a");
    w.setAttribute("data-ref", "m.notif-warning"); w.setAttribute("role", "alert");
    w.href = "/project/commander/settings";
    w.style.cssText = "box-sizing:border-box;min-height:44px;margin:8px 16px;padding:10px 12px;border-radius:10px;background:#fef3c7;color:#92400e;font:600 13px Inter,system-ui,sans-serif;text-decoration:none";
    // An inline display beats the hidden attribute, so set both together.
    var show = function (on) { w.hidden = !on; w.style.display = on ? "block" : "none"; };
    show(false);
    w.textContent = "No notification channel set. A failed sprint will go unnoticed. Set up ntfy in Settings.";
    fetch("/api/notifications/channel").then(function (r) { return r.json(); })
      .then(function (c) { show(!!c && c.active === "none"); }).catch(function () {});
    return w;
  }

  function render(host, status, attention) {
    setHtml(host.querySelector('[data-ref="m.autopilot"]'), autopilotHtml(status && status.autopilot));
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
    ".mn-ap{background:#1E1B4B;color:#E0E7FF;border-radius:16px;padding:16px;display:flex;flex-direction:column;gap:12px}.mn-ap b{color:#fff;font-size:16px}.mn-ap-until{margin-left:auto;font-size:12px}" +
    ".mn-ap-grid{display:grid;grid-template-columns:80px minmax(0,1fr) auto;gap:8px 10px;align-items:center;font-size:13px}.mn-ap-bar{height:8px;background:#312E81;border-radius:4px;overflow:hidden}.mn-ap-bar i{display:block;height:100%;background:#16A34A}" +
    ".mn-ap-line{font-size:13px;line-height:1.5}.mn-ap-btn{flex:1;display:inline-flex;align-items:center;justify-content:center;min-height:44px;padding:0 14px;box-sizing:border-box;border:1px solid #4338CA;border-radius:10px;background:transparent;color:#E0E7FF;font:600 14px Inter,system-ui,sans-serif;text-decoration:none;cursor:pointer}" +
    ".mn-ap-open{background:#fff;border-color:#fff;color:#18181B}.mn-ap-stop{color:#FCA5A5;border-color:#7F1D1D}.mn-ap-btn[disabled]{opacity:.5}.mn-ap-confirm{background:#312E81;border-radius:12px;padding:12px;display:flex;flex-direction:column;gap:10px;font-size:13px}.mn-ap-confirm[hidden],.mn-ap .mn-err[hidden]{display:none}.mn-ap .mn-err{color:#FCA5A5;padding:0}" +
    ".mn-need+.mn-need{border-top:1px solid var(--border,#f0f0f2)}.mn-chip{font-size:11px;font-weight:600;padding:3px 8px;border-radius:999px;white-space:nowrap}" +
    ".mn-what{font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}" +
    ".mn-btn{display:inline-flex;align-items:center;justify-content:center;min-width:64px;min-height:44px;padding:0 14px;box-sizing:border-box;border:1px solid var(--text,#18181b);border-radius:10px;background:var(--text,#18181b);color:var(--bg,#fff);font:600 14px Inter,system-ui,sans-serif;text-decoration:none;cursor:pointer}" +
    ".mn-confirm{padding:0 14px 12px;font-size:13px;display:flex;flex-direction:column;gap:8px}.mn-confirm[hidden]{display:none}.mn-confirm ul{margin:0;padding-left:18px}.mn-confirm .mn-row{gap:8px}.mn-confirm .mn-btn{flex:1}.mn-btn[disabled]{opacity:.5}.mn-err{color:#b91c1c;font-size:12px;padding:0 14px 10px}.mn-err[hidden]{display:none}" +
    ".mn-stale{position:fixed;left:16px;right:16px;bottom:calc(64px + env(safe-area-inset-bottom,0px));padding:8px 12px;border-radius:10px;background:#FEF3C7;color:#92400E;font-size:12px;text-align:center;pointer-events:none;z-index:5}.mn-stale[hidden]{display:none}" +
    ".mn-empty{padding:14px;border:1px dashed var(--border,#e4e4e7);border-radius:12px;text-align:center;color:var(--text-sub,#71717a);min-height:44px;box-sizing:border-box}}";

  function readCache() {
    try { return JSON.parse(localStorage.getItem(CACHE_KEY) || "null"); } catch (_) { return null; }
  }
  function writeCache(c) { try { localStorage.setItem(CACHE_KEY, JSON.stringify(c)); } catch (_) { /* quota */ } }

  /* Pause / Resume post immediately; Stop asks first via the in-card confirm sheet. */
  function apAction(host, btn, ap) {
    var act = btn.getAttribute("data-ap"), card = btn.closest('[data-ref="ap.m-card"]');
    var conf = card.querySelector(".mn-ap-confirm"), err = card.querySelector(".mn-err");
    if (act === "stop-ask") { conf.hidden = false; return; }
    if (act === "stop-cancel") { conf.hidden = true; return; }
    if (!ap) return;
    var w = window.commanderMobileToken ? window.commanderMobileToken.write : fetch.bind(window);
    btn.disabled = true; err.hidden = true;
    w("/api/autopilot/" + encodeURIComponent(ap.autopilot_id) + "/" + act, { method: "POST" }).then(function (r) {
      if (!r.ok) throw new Error("Could not " + act + " autopilot");
      if (window.commanderStatus && window.commanderStatus.refresh) window.commanderStatus.refresh();
    }).catch(function (e) { err.textContent = e && e.message ? e.message : "Could not " + act; err.hidden = false; btn.disabled = false; });
  }

  /* Settings row: save the API token ahead of time so a later write never waits on a prompt. */
  function paintToken(host) {
    var row = host.querySelector('[data-ref="m.token-row"]'), tk = window.commanderMobileToken;
    if (!row || !tk) return;
    var has = tk.hasToken();
    row.innerHTML = '<div class="mn-token-row" style="display:flex;align-items:center;gap:10px;padding:12px 0"><span class="mn-token-text" style="flex:1;font-size:14px">API token: ' +
      (has ? "saved on this phone" : "not set") + '</span><button type="button" class="mn-btn" data-token-act="' + (has ? "clear" : "set") +
      '" style="min-height:44px;padding:0 14px">' + (has ? "Remove" : "Set token") + "</button></div>";
  }

  function listHtml(items) {
    return items.length ? "<ul>" + items.map(function (i) { return "<li>#" + esc(i.number) + " " + esc(i.title) + "</li>"; }).join("") + "</ul>" : " none";
  }
  /* Sign off needs a confirm: show what will close and what goes to the backlog first (#3087). */
  function uatConfirm(el, btn, n, state, paint, reload) {
    var box = el.querySelector(".mn-confirm"), err = el.querySelector(".mn-err"), r = n.row;
    var w = window.commanderMobileToken ? window.commanderMobileToken.write : fetch.bind(window);
    if (!box.hidden) return;
    err.hidden = true; btn.disabled = true;
    fetch("/api/sprints/" + encodeURIComponent(r.sprint) + "/uat-preview?project=" + encodeURIComponent(r.repo)).then(function (x) {
      if (!x.ok) throw new Error("Could not load the sign-off preview");
      return x.json();
    }).then(function (p) {
      var back = p.move_to_backlog || [];
      box.innerHTML = "<div><b>Will close " + (p.count || 0) + " ticket" + (p.count === 1 ? "" : "s") + ":</b>" + listHtml(p.issues || []) + "</div>" +
        "<div><b>Goes to the backlog (" + back.length + "):</b>" + listHtml(back) + "</div>" +
        '<div class="mn-row"><button type="button" class="mn-btn" data-uat="cancel" style="background:transparent;color:inherit">Cancel</button>' +
        '<button type="button" class="mn-btn" data-uat="confirm">Sign off ' + (p.count || 0) + "</button></div>";
      box.hidden = false; btn.hidden = true;
      box.onclick = function (ev) {
        var b = ev.target.closest && ev.target.closest("[data-uat]"); if (!b) return;
        if (b.getAttribute("data-uat") === "cancel") { box.hidden = true; btn.hidden = false; btn.disabled = false; return; }
        b.disabled = true;
        w("/api/sprints/" + encodeURIComponent(r.sprint) + "/uat-signoff", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ project: r.repo }) })
          .then(function (x) { if (!x.ok) throw new Error("HTTP " + x.status); })
          .then(function () {
            state.attention = { rows: (state.attention.rows || []).filter(function (x) { return x.id !== r.id; }) };
            paint(); reload();
          }).catch(function (e) { err.textContent = "Sign off failed: " + (e && e.message ? e.message : e); err.hidden = false; b.disabled = false; });
      };
    }).catch(function (e) { err.textContent = e && e.message ? e.message : "Sign off failed"; err.hidden = false; btn.disabled = false; });
  }

  function mount(doc) {
    var style = doc.createElement("style");
    style.textContent = CSS;
    doc.head.appendChild(style);
    var host = doc.createElement("div");
    host.className = "mn-root";
    host.setAttribute("data-ref", "m.now");
    host.innerHTML = '<div data-ref="m.autopilot"></div><section data-ref="m.running"></section><section data-ref="m.needs-you"></section><section data-ref="m.idle-projects"></section><section class="mn-token" data-ref="m.token-row"></section>';
    host.insertBefore(warnEl(doc), host.firstChild);
    paintToken(host);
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
      var tb = ev.target.closest && ev.target.closest("[data-token-act]");
      if (tb && window.commanderMobileToken) {
        var tk = window.commanderMobileToken;
        if (tb.getAttribute("data-token-act") === "clear") { tk.clearToken(); paintToken(host); }
        else tk.prompt().then(function (t) { if (t) tk.setToken(t); paintToken(host); });
        return;
      }
      var apb = ev.target.closest && ev.target.closest("[data-ap]");
      if (apb) { apAction(host, apb, state.status && state.status.autopilot); return; }
      var btn = ev.target.closest && ev.target.closest(".mn-need .mn-btn");
      if (!btn) return;
      var el = btn.closest(".mn-need"), err = el.querySelector(".mn-err");
      var n = (host._needs || []).filter(function (x) { return x.row.id === el.getAttribute("data-id"); })[0];
      if (n && n.type === "uat") { uatConfirm(el, btn, n, state, paint, loadAttention); return; }
      var act = n && n.action;
      if (!act) { err.textContent = "Action no longer available."; err.hidden = false; return; }
      if (!act.url) { window.location.href = act.href; return; } // Finish / Fix: existing page handlers
      btn.disabled = true; err.hidden = true;
      (window.commanderMobileToken ? window.commanderMobileToken.write : fetch.bind(window))(act.url, { method: act.method || "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(act.body || {}) })
        .then(function (r) {
          if (!r.ok) return r.text().then(function (t) { throw new Error(t || "HTTP " + r.status); });
          state.attention = { rows: (state.attention.rows || []).filter(function (x) { return x.id !== n.row.id; }) };
          paint(); loadAttention();
        }).catch(function (e) {
          err.textContent = n.label + " failed: " + (e && e.message ? e.message : e);
          err.hidden = false; btn.disabled = false;
        });
    });
  }

  var api = { fmtDur: fmtDur, autopilotHtml: autopilotHtml, groupStatus: groupStatus, needsYou: needsYou, ACTIONS: ACTIONS, render: render, CSS: CSS };
  if (typeof window !== "undefined" && typeof document !== "undefined" && document.querySelector) {
    window.commanderMobileNow = api;
    var go = function () { if (document.querySelector('[data-ref="overview.root"]')) mount(document); };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", go); else go();
  }
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
