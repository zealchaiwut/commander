/* Persistent left sidebar shell (issue #2492). Vanilla JS, desktop only; colours come from tokens.css so it follows the dark and light theme.
 * Loaded by every page; renders nav[data-ref="shell.sidebar"] from GET /api/sidebar. */
(function () {
  "use strict";

  var COLORS = {
    gray: "#6b7280", blue: "#3b82f6", green: "#16a34a", purple: "#8b5cf6",
    red: "#dc2626", orange: "#ea580c", yellow: "#ca8a04", pink: "#db2777",
    cyan: "#0891b2", indigo: "#4f46e5", amber: "#d97706",
  };

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function currentSlug(pathname) {
    var m = /^\/project\/([^/]+)/.exec(pathname || "");
    return m ? decodeURIComponent(m[1]) : null;
  }

  function isSettingsPath(pathname) {
    return /^\/project\/[^/]+\/global-settings\/?$/.test(pathname || "") || /^\/settings\/(diagnostics|dev-report)\/?$/.test(pathname || "");
  }

  function sprintPillText(sr) {
    var label = String(sr.label || "").replace(/^sprint-/, "S");
    var p = sr.progress;
    return p && p.total ? label + " " + p.done + "/" + p.total : label;
  }

  var STATUS_TAG = { running: "running", "uat-pending": "UAT pending", idle: "idle" };
  var STATUS_DOT = { running: "#3b82f6", "uat-pending": "#d97706", idle: "#9ca3af" };

  /* The square is the project's own colour (#3108), never its status; status lives in the pill. */
  function dotColor(c) { return /^#[0-9a-fA-F]{6}$/.test(String(c || "")) ? String(c).toUpperCase() : "#6B7280"; }

  /* Status tag text + dot colour follow project status (#2840). */
  function statusInfo(p) {
    var st = STATUS_TAG[p.status] ? p.status : p.sprint_running ? "running" : "idle";
    var tag = st === "running" && p.sprint_running ? sprintPillText(p.sprint_running) : STATUS_TAG[st];
    return { status: st, tag: tag, color: STATUS_DOT[st], label: p.name + ": " + STATUS_TAG[st] };
  }

  /* Environment chip text from instance config + build id (#2845), e.g. "UAT · :8001 · develop 37ce439a". */
  function envChipText(info) {
    info = info || {};
    var env = String(info.env || info.environment || "").toLowerCase();
    var label = env === "prd" ? "PRD" : env ? env.toUpperCase() : "";
    var parts = [];
    if (label) parts.push(label);
    if (info.port) parts.push(":" + info.port);
    var sha = String(info.sha || "").slice(0, 8);
    var build = (info.branch && info.branch !== "unknown" ? info.branch + " " : "") + (sha && sha !== "unknown" ? sha : "");
    if (build.trim()) parts.push(build.trim());
    return parts.join(" · ");
  }

  function buildIdText(info) {
    info = info || {};
    var sha = String(info.sha || "").slice(0, 7);
    if (!sha || sha === "unknown") return "";
    return (info.branch && info.branch !== "unknown" ? info.branch : "build") + "@" + sha;
  }

  /* Accessible name for a sidebar project link: project name plus status. */
  function projectAriaLabel(p) {
    var si = statusInfo(p);
    return p.name + " — " + STATUS_TAG[si.status];
  }

  /* Autopilot entry (#3028): hidden until a run has ever existed; chip only while running. */
  var MOON = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>';

  function apStopText(iso) {
    var d = new Date(iso);
    if (!iso || isNaN(d.getTime())) return "";
    return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
  }

  function apPillText(ap) {
    var pos = ap && ap.position;
    return pos && pos.y ? "AP " + pos.x + "/" + pos.y : "AP";
  }

  function autopilotEntryHtml(ap, pathname) {
    if (!ap || !ap.ever_run) return "";
    var on = /^\/autopilot(\/|$)/.test(pathname || "");
    var t = ap.active ? apStopText(ap.stop_at) : "";
    return '<a class="ss-item ss-ap' + (on ? " ss-on" : "") + '" href="/autopilot" data-ref="ap.sidebar"' +
      (on ? ' aria-current="page"' : "") + ">" + MOON + '<span class="ss-name">Autopilot</span>' +
      (ap.active ? '<span class="ss-pill ss-pill-ap" data-ref="ap.sidebar.chip">' + (t ? "until " + esc(t) : esc(ap.status || "running")) + "</span>" : "") +
      "</a>";
  }

  function skeletonHtml() {
    var h = '<div class="ss-brand"><b>Commander</b></div>' +
      '<a class="ss-item" href="/" data-ref="shell.sidebar.overview">Overview<span class="ss-badge ss-badge-loading" data-ref="shell.sidebar.attention-badge" aria-busy="true"><span class="ss-spin" role="presentation"></span></span></a>' +
      '<div class="ss-hdr">PROJECTS</div>' +
      '<div class="ss-projects" data-ref="shell.sidebar.skeleton" aria-busy="true">';
    for (var i = 0; i < 3; i++) h += '<div class="ss-skel" aria-hidden="true"></div>';
    return h + "</div>";
  }

  /* Pure renderer — exported for tests. */
  function renderSidebar(data, pathname) {
    if (data && data.loading) return skeletonHtml();
    var envInfo = (data && data.env_info) || null;
    var projects = (data && data.projects) || [];
    var count = (data && data.attention_count) || 0;
    var failedN = (data && data.sprints_failed) || 0;
    var signoffN = (data && data.sprints_to_sign_off) || 0;
    var slug = currentSlug(pathname);
    var onSettings = isSettingsPath(pathname);
    var onOverview = pathname === "/" || pathname === "/home";
    var h = "";

    h += '<div class="ss-brand" data-ref="shell.sidebar.brand"><b>Commander</b>' +
      (envInfo && envChipText(envInfo)
        ? ' <span class="ss-env ss-env-' + esc(String(envInfo.env || "").toLowerCase()) + '" data-ref="shell.sidebar.env-chip">' + esc(envChipText(envInfo)) + "</span>"
        : "") +
      '<button type="button" class="ss-toggle" data-ref="shell.sidebar.toggle" aria-label="Toggle sidebar" aria-expanded="true">&#9776;</button></div>';
    h += '<a class="ss-item' + (onOverview ? " ss-on" : "") + '" href="/" data-ref="shell.sidebar.overview"' +
      (onOverview ? ' aria-current="page"' : "") + ">Overview" +
      (failedN > 0 || signoffN > 0
        ? '<span class="ss-badge" data-ref="shell.sidebar.attention-badge">' +
          (failedN > 0 ? esc(failedN) + " failed" : "") + (failedN > 0 && signoffN > 0 ? " · " : "") +
          (signoffN > 0 ? esc(signoffN) + " to sign off" : "") + "</span>"
        : count > 0
          ? '<span class="ss-badge" data-ref="shell.sidebar.attention-badge">' + esc(count) + "</span>"
          : "") + "</a>";
    h += autopilotEntryHtml(data && data.autopilot, pathname);
    h += '<div class="ss-hdr">PROJECTS</div>';
    h += '<div class="ss-projects" data-ref="shell.sidebar.projects">';
    projects.forEach(function (p) {
      var active = !onSettings && p.slug === slug;
      var si = statusInfo(p);
      h += '<a class="ss-item' + (active ? " ss-on" : "") + '" href="/project/' + encodeURIComponent(p.slug) +
        '/sprint-mgmt?view=' + (p.sprint_running ? 'run' : 'plan') + '" data-ref="shell.sidebar.project" data-slug="' + esc(p.slug) + '"' +
        ' aria-label="' + esc(projectAriaLabel(p)) + '"' +
        (active ? ' aria-current="page"' : "") + '><span class="ss-dot" data-ref="ov.sidebar-color" data-color="' + dotColor(p.color) + '" style="background:' + dotColor(p.color) +
        '" aria-hidden="true"></span>' +
        '<span class="ss-name">' + esc(p.name) + "</span>" +
        (p.autopilot ? '<span class="ss-pill ss-pill-ap" data-ref="ap.sidebar.project-pill">' + esc(apPillText(p.autopilot)) + "</span>" : "") +
        '<span class="ss-pill ss-pill-' + si.status + '" data-ref="' + (p.sprint_running ? "shell.sidebar.sprint-pill" : "shell.sidebar.status-tag") + '" data-status="' + si.status +
        '">' + esc(si.tag) + "</span></a>";
    });
    h += "</div>";
    var settingsSlug = slug || (projects[0] && projects[0].slug) || "";
    h += '<a class="ss-item ss-settings' + (onSettings ? " ss-on" : "") + '" data-ref="shell.sidebar.global-settings" href="' +
      (settingsSlug ? "/project/" + encodeURIComponent(settingsSlug) + "/global-settings" : "/") + '"' +
      (onSettings ? ' aria-current="page"' : "") + ">Global settings</a>";
    if (envInfo && buildIdText(envInfo))
      h += '<div class="ss-build" data-ref="shell.sidebar.build-id">' + esc(buildIdText(envInfo)) + "</div>";
    return h;
  }

  var CSS =
    'body{padding-left:240px;box-sizing:border-box}' +
    'nav[data-ref="shell.sidebar"]{position:fixed;left:0;top:0;bottom:0;width:240px;z-index:900;box-sizing:border-box;' +
    "background:var(--surface);border-right:1px solid var(--border);padding:16px 12px;display:flex;flex-direction:column;gap:2px;" +
    "font:13px/1.4 Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',system-ui,sans-serif;color:var(--text)}" +
    ".ss-brand{padding:4px 10px 18px;font-size:14px}" +
    ".ss-hdr{font-size:12px;font-weight:600;color:var(--text-sub);padding:18px 10px 6px;letter-spacing:.04em}" +
    ".ss-projects{flex:1 1 auto;min-height:0;overflow-y:auto;display:flex;flex-direction:column;gap:2px}" +
    ".ss-item{display:flex;align-items:center;gap:8px;padding:7px 10px;border-radius:6px;color:var(--text-muted);text-decoration:none}" +
    ".ss-item:hover{background:var(--surface-hover);color:var(--text)}.ss-on,.ss-on:hover{background:var(--surface-2);color:var(--text);font-weight:600}" +
    ".ss-dot{width:10px;height:10px;border-radius:3px;flex:none;background:var(--text-muted)}" +
    ".ss-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}" +
    ".ss-badge{margin-left:auto;background:var(--color-fail);color:var(--color-fail-fg);border-radius:10px;padding:1px 8px;font-size:12px;font-weight:600}" +
    ".ss-pill{margin-left:auto;font-size:12px;color:var(--color-info-fg);background:var(--color-info);border-radius:10px;padding:1px 8px;white-space:nowrap}" +
    ".ss-pill-uat-pending{color:var(--color-warn-fg);background:var(--color-warn)}.ss-pill-idle{color:var(--text-sub);background:var(--surface-2)}" +
    ".ss-pill-ap{color:var(--color-info-fg);background:var(--color-info)}.ss-ap{color:var(--color-info-fg);font-weight:600}" +
    ".ss-tools{flex:none;margin-top:8px;display:flex;flex-direction:column;gap:2px}" +
    ".ss-settings{flex:none;margin-top:8px;border-top:1px solid var(--border);border-radius:0 0 6px 6px;padding-top:12px}" +
    ".ss-env{font-size:12px;font-weight:600;padding:1px 8px;border-radius:10px;background:var(--surface-2);color:var(--text-muted);white-space:nowrap}" +
    ".ss-env-uat{background:var(--color-warn);color:var(--color-warn-fg)}.ss-env-dev{background:var(--color-info);color:var(--color-info-fg)}" +
    ".ss-toggle{display:none;margin-left:auto;background:none;border:0;cursor:pointer;font-size:16px;color:var(--text-muted);border-radius:6px}" +
    ".ss-build{margin-top:8px;padding:0 10px;font:12px ui-monospace,monospace;color:var(--text-sub);overflow:hidden;text-overflow:ellipsis}" +
    ".ss-badge-loading{background:transparent;padding:1px 0}.ss-spin{display:inline-block;width:14px;height:14px;box-sizing:border-box;border:2px solid var(--border);border-top-color:var(--blue,#2563eb);border-radius:50%;animation:ss-spin .8s linear infinite;vertical-align:middle}@keyframes ss-spin{to{transform:rotate(360deg)}}@media (prefers-reduced-motion:reduce){.ss-spin{animation:none}}" +
    ".ss-skel{height:28px;border-radius:6px;background:linear-gradient(90deg,var(--surface-2),var(--border),var(--surface-2))}" +
    ".ss-item:focus-visible,.ss-toggle:focus-visible{outline:2px solid var(--blue);outline-offset:-2px}" +
    "@media (pointer:coarse){.ss-item{min-height:44px}.ss-toggle{min-width:44px;min-height:44px}}" +
    "@media (max-width:899px){body{padding-left:56px}nav[data-ref=\"shell.sidebar\"]{width:56px;padding:16px 6px}" +
    "nav[data-ref=\"shell.sidebar\"] .ss-name,nav[data-ref=\"shell.sidebar\"] .ss-pill,nav[data-ref=\"shell.sidebar\"] .ss-badge,nav[data-ref=\"shell.sidebar\"] .ss-hdr,nav[data-ref=\"shell.sidebar\"] .ss-tools,nav[data-ref=\"shell.sidebar\"] .ss-settings,nav[data-ref=\"shell.sidebar\"] .ss-build,nav[data-ref=\"shell.sidebar\"] .ss-env,nav[data-ref=\"shell.sidebar\"] .ss-brand b{display:none}" +
    ".ss-toggle{display:block;margin:0 auto}" +
    "body.ss-open{padding-left:56px}body.ss-open nav[data-ref=\"shell.sidebar\"]{width:240px;padding:16px 12px;box-shadow:2px 0 12px rgba(0,0,0,.15)}" +
    "body.ss-open nav[data-ref=\"shell.sidebar\"] .ss-name,body.ss-open nav[data-ref=\"shell.sidebar\"] .ss-pill,body.ss-open nav[data-ref=\"shell.sidebar\"] .ss-badge,body.ss-open nav[data-ref=\"shell.sidebar\"] .ss-hdr,body.ss-open nav[data-ref=\"shell.sidebar\"] .ss-tools,body.ss-open nav[data-ref=\"shell.sidebar\"] .ss-settings,body.ss-open nav[data-ref=\"shell.sidebar\"] .ss-build,body.ss-open nav[data-ref=\"shell.sidebar\"] .ss-env,body.ss-open nav[data-ref=\"shell.sidebar\"] .ss-brand b{display:revert}}" +
    "@media (max-width:699px){body{padding-left:0}nav[data-ref=\"shell.sidebar\"]{display:none}}";

  function mount(doc, data, pathname) {
    var nav = doc.querySelector('[data-ref="shell.sidebar"]');
    if (!nav) {
      var style = doc.createElement("style");
      style.textContent = CSS;
      doc.head.appendChild(style);
      nav = doc.createElement("nav");
      nav.setAttribute("data-ref", "shell.sidebar");
      nav.setAttribute("aria-label", "Commander");
      doc.body.insertBefore(nav, doc.body.firstChild);
    }
    nav.innerHTML = renderSidebar(data, pathname);
    var tg = nav.querySelector(".ss-toggle");
    if (tg && tg.addEventListener) tg.addEventListener("click", function () {
      var open = doc.body.classList.toggle("ss-open");
      tg.setAttribute("aria-expanded", open ? "true" : "false");
    });
    return nav;
  }

  function load() {
    var loc = window.location;
    if (!document.querySelector('[data-ref="shell.sidebar"] .ss-item')) mount(document, { loading: true }, loc.pathname);
    var envP = fetch("/api/version", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
    var portP = fetch("/api/environment", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
    fetch("/api/sidebar", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d) return;
        return Promise.all([envP, portP]).then(function (v) {
          if (v[0]) { d.env_info = v[0]; d.env_info.port = loc.port || (loc.protocol === "https:" ? "443" : "80"); }
          mount(document, d, loc.pathname);
          if (v[0]) window.commanderEnvInfo = d.env_info;
          if (v[0]) document.dispatchEvent(new CustomEvent("commander:env", { detail: d.env_info }));
        });
      })
      .catch(function () { /* keep the skeleton */ });
  }

  if (typeof window !== "undefined") window.commanderSidebar = { renderSidebar: renderSidebar, envChipText: envChipText, sprintPillText: sprintPillText };
  if (typeof module !== "undefined" && module.exports) module.exports = { renderSidebar: renderSidebar, envChipText: envChipText, buildIdText: buildIdText, sprintPillText: sprintPillText, CSS: CSS };
  if (typeof document !== "undefined" && document.body !== undefined) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", load);
    else load();
    // Issue #2922: no own timer. Reload when the shared /api/status poll (10s) reports a
    // running/attention change; fall back to the old 60s timer only if the poller is absent.
    var _sig = null;
    function _hook() {
      var cs = window.commanderStatus;
      if (!cs) return false;
      cs.subscribe(function (st) {
        var sig = JSON.stringify(((st && st.projects) || []).map(function (p) {
          return [p.project, p.running, p.needs_attention && p.needs_attention.count, p.autopilot && p.autopilot.position && p.autopilot.position.x];
        })) + JSON.stringify((st && st.autopilot) || null);
        if (_sig !== null && sig !== _sig) load();
        _sig = sig;
      });
      cs.start();
      return true;
    }
    window.addEventListener("load", function () {
      if (!_hook()) setInterval(function () { if (!document.hidden) load(); }, 60000);
    });
  }
})();
