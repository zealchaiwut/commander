/* Mobile shell (issue #2932). Below 768px: bottom tab bar (Now · Plan · Create) + compact header
 * (title, Live dot, usage chip, ICA chip) replace the sidebar and desktop header actions.
 * Desktop-only screens show an "Open on desktop" notice. >= 768px: nothing is visible and the
 * desktop layout is untouched (all rules live inside max-width:767px).
 * Data comes from the shared status poller (window.commanderStatus, #2922); this file starts no timer. */
(function () {
  "use strict";

  var CSS =
    ".ms-bar,.ms-head,.ms-desktop{display:none}" +
    "@media (max-width:767px){" +
    "html,body{overflow-x:hidden;max-width:100vw}" +
    "body{padding-left:0!important;padding-bottom:calc(56px + env(safe-area-inset-bottom,0px))!important}" +
    "nav[data-ref=\"shell.sidebar\"]{display:none!important}" +
    ".proj-header-actions,.proj-mobile-switcher{display:none!important}" +
    ".ms-head{display:flex;align-items:center;gap:10px;padding:calc(14px + env(safe-area-inset-top,0px)) 16px 10px;background:var(--bg,#f4f4f5);color:var(--text,#18181b)}" +
    ".ms-title{flex:1;min-width:0;font:700 18px/1.2 Inter,system-ui,sans-serif}" +
    ".ms-live{display:inline-flex;align-items:center;gap:6px;font:12px Inter,system-ui,sans-serif;color:var(--text-sub,#52525b)}" +
    ".ms-dot{width:7px;height:7px;border-radius:50%;background:#a1a1aa}" +
    ".ms-live[data-state=live] .ms-dot{background:#16a34a}.ms-live[data-state=error] .ms-dot{background:#dc2626}" +
    ".ms-chip{font:600 11px Inter,system-ui,sans-serif;padding:3px 8px;border-radius:999px;white-space:nowrap;background:var(--surface,#fff);border:1px solid var(--border,#e4e4e7);color:var(--text-muted,#3f3f46)}" +
    ".ms-chip[hidden]{display:none}" +
    ".ms-bar{display:flex;position:fixed;left:0;right:0;bottom:0;z-index:1000;box-sizing:border-box;min-height:calc(56px + env(safe-area-inset-bottom,0px));padding-bottom:env(safe-area-inset-bottom,0px);background:var(--surface,#fff);border-top:1px solid var(--border,#e4e4e7)}" +
    ".ms-tab{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;min-height:56px;font:600 11px Inter,system-ui,sans-serif;color:var(--text-sub,#71717a);text-decoration:none}" +
    ".ms-tab.on{color:var(--text,#18181b)}.ms-tab.on svg{stroke-width:2.6}" +
    ".ms-head--proj{flex-wrap:wrap;row-gap:4px}" +
    ".ms-proj{flex:1;min-width:0;display:flex;align-items:center;gap:8px;position:relative;font:700 18px/1.2 Inter,system-ui,sans-serif}" +
    ".ms-proj-icon{width:28px;height:28px;border-radius:7px;display:inline-flex;align-items:center;justify-content:center;flex:none;color:#fff;font-size:14px;background:#71717a}" +
    ".ms-proj-name{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}" +
    ".ms-proj-caret{flex:none;color:var(--text-sub,#71717a);font-size:12px}" +
    ".ms-proj-select{position:absolute;inset:0;width:100%;height:100%;opacity:0;font-size:16px;cursor:pointer}" +
    ".ms-issues{flex:none;font:500 13px Inter,system-ui,sans-serif;color:var(--link,#2563eb);text-decoration:none;white-space:nowrap}" +
    ".ms-issues[hidden]{display:none}" +
    ".ms-envrow{flex-basis:100%;order:10}.ms-envrow[hidden]{display:none}" +
    ".ms-envrow .env-chip{display:inline-block}" +
    ".proj-header-row{display:none!important}" +
    "#smgmt-subview-history .hist-filter-row{display:flex;flex-direction:column;gap:8px;align-items:stretch}" +
    "#smgmt-subview-history .hist-search{width:100%;height:40px;box-sizing:border-box;font-size:16px}" +
    "#smgmt-subview-history .hist-status-chips{display:flex;flex-wrap:nowrap;overflow-x:auto;gap:8px;padding:0;background:none;border:0;-webkit-overflow-scrolling:touch;scrollbar-width:none}" +
    "#smgmt-subview-history .hist-status-chips::-webkit-scrollbar{display:none}" +
    "#smgmt-subview-history .hist-status-chip{flex:none;height:32px;box-sizing:border-box;padding:0 14px;white-space:nowrap;border:1px solid var(--border,#e4e4e7);border-radius:999px;background:var(--surface,#fff)}" +
    "#smgmt-subview-history .hist-status-chip.on{background:#18181B;color:#fff;border-color:#18181B}" +
    "#smgmt-subview-history .hist-row{height:auto;flex-wrap:wrap;row-gap:8px;padding:10px 12px}" +
    "#smgmt-subview-history .hist-row .hist-head-stats{flex:1 1 0}" +
    "#smgmt-subview-history .hist-row-right{flex:1 1 100%;margin-left:0;display:flex;gap:8px;min-width:0}" +
    "#smgmt-subview-history .hist-row-right .hist-primary-btn{flex:1;min-width:0;height:40px;justify-content:center}" +
    "#smgmt-subview-history .hist-row-right .hist-menu{flex:none}" +
    "#smgmt-subview-history .hist-row-right .hist-menu-btn{width:40px;height:40px;display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box}" +
    "#smgmt-subview-history [data-ref=\"plan.new-sprint\"],.plan-new-sprint,#smgmt-new-sprint-btn{display:none!important}" +
    "html:has(body.mds-lock),html:has(body.mrs-lock),html:has(body.mtk-lock),body.mds-lock,body.mrs-lock,body.mtk-lock{overflow:hidden!important;overscroll-behavior:none}" +
    "body.ms-desktop-only>*:not(.ms-keep){display:none!important}" +
    "body.ms-desktop-only .ms-desktop{display:block;margin:24px 16px;padding:20px;text-align:center;border:1px solid var(--border,#e4e4e7);border-radius:14px;background:var(--surface,#fff);color:var(--text,#18181b);font:600 15px Inter,system-ui,sans-serif}" +
    "}";

  var ICONS = {
    now: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    plan: '<rect x="3" y="4" width="18" height="5" rx="1"/><rect x="3" y="11" width="18" height="5" rx="1"/><path d="M3 19h10"/>',
    create: '<path d="M12 5v14M5 12h14"/>',
  };

  function slugOf(pathname) {
    var m = /^\/project\/([^/]+)/.exec(pathname || "");
    return m ? decodeURIComponent(m[1]) : null;
  }

  /* Desktop-only screens: Deploy, Settings (+ global/diagnostics/dev-report), tickets/backlog. */
  function isDesktopOnly(pathname, search) {
    pathname = pathname || "";
    var view = (new URLSearchParams(search || "").get("view") || "").toLowerCase();
    if (/^\/settings\//.test(pathname)) return true;
    return /^\/project\/[^/]+\/(deploy|settings|global-settings|tickets|failures|logs|metrics|analytics)\/?$/.test(pathname);
  }

  function activeTab(pathname, search) {
    var view = (new URLSearchParams(search || "").get("view") || "").toLowerCase();
    if (/^\/project\/[^/]+\/bulk-create\/?$/.test(pathname || "")) return "create";
    if (view === "plan" || view === "board") return "plan";
    if (!view && /^\/project\/[^/]+\/sprint-mgmt\/?$/.test(pathname || "")) return "plan";
    return "now";
  }

  function tabHref(tab, slug) {
    if (tab === "now" || !slug) return tab === "now" ? "/" : null;
    var base = "/project/" + encodeURIComponent(slug);
    return tab === "plan" ? base + "/sprint-mgmt?view=plan" : base + "/bulk-create";
  }

  function usageText(st) {
    var p = st && st.usage && st.usage.providers && st.usage.providers.subscription;
    return p && typeof p.pct === "number" ? "Sub " + Math.round(p.pct) + "%" : "";
  }
  function icaText(st) {
    var s = st && st.ica_slots;
    if (!s || s.provider !== "ica") return "";
    return "ICA " + ((s.in_use || []).length) + "/" + (s.cap == null ? "?" : s.cap);
  }

  function build(doc, loc) {
    var slug = slugOf(loc.pathname);
    var active = activeTab(loc.pathname, loc.search);
    var style = doc.createElement("style");
    style.textContent = CSS;
    doc.head.appendChild(style);

    var head = doc.createElement("header");
    head.className = "ms-head ms-keep";
    head.setAttribute("data-ref", "m.header");
    var titleHtml = slug
      ? '<div class="ms-proj" data-ref="m.project"><span class="ms-proj-icon"><i class="ti ti-folder"></i></span><span class="ms-proj-name"></span><span class="ms-proj-caret" aria-hidden="true">▾</span>' +
        '<select class="ms-proj-select" aria-label="Switch project"></select></div>' +
        '<a class="ms-issues" target="_blank" rel="noopener noreferrer" hidden>Issues ↗</a>'
      : '<div class="ms-title">' + (active === "plan" ? "Plan" : active === "create" ? "Create" : "Now") + '</div>';
    if (slug) head.className += " ms-head--proj";
    head.innerHTML = titleHtml +
      '<span class="ms-live" data-state="pending" role="status"><span class="ms-dot"></span><span class="ms-live-text">Live</span></span>' +
      '<span class="ms-chip ms-usage" hidden></span><span class="ms-chip ms-ica" hidden></span>' +
      (slug ? '<div class="ms-envrow" hidden><span class="env-chip"></span></div>' : "");
    doc.body.insertBefore(head, doc.body.firstChild);

    var notice = doc.createElement("div");
    notice.className = "ms-desktop ms-keep";
    notice.setAttribute("data-ref", "m.desktop-only");
    notice.textContent = "Open on desktop";
    doc.body.insertBefore(notice, head.nextSibling);

    var bar = doc.createElement("nav");
    bar.className = "ms-bar ms-keep";
    bar.setAttribute("data-ref", "m.tabbar");
    bar.setAttribute("aria-label", "Main");
    var labels = { now: "Now", plan: "Plan", create: "Create" };
    bar.innerHTML = ["now", "plan", "create"].map(function (t) {
      var href = tabHref(t, slug) || "#";
      return '<a class="ms-tab' + (t === active && !isDesktopOnly(loc.pathname, loc.search) ? " on" : "") + '" data-tab="' + t + '" href="' + href + '"' +
        (t === active ? ' aria-current="page"' : "") + '><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">' +
        ICONS[t] + "</svg>" + labels[t] + "</a>";
    }).join("");
    doc.body.appendChild(bar);

    if (isDesktopOnly(loc.pathname, loc.search)) doc.body.classList.add("ms-desktop-only");
    return { head: head, bar: bar, slug: slug };
  }

  /* Project header (#3061): mirror name/icon/Issues/env from the page's own header, which updates
   * after /api/home loads; the hidden desktop header stays the single data owner. */
  function syncProject(head, doc, slug) {
    if (!slug) return;
    var name = head.querySelector(".ms-proj-name");
    if (!name) return;
    var sel = head.querySelector(".ms-proj-select");
    if (!sel || !sel.addEventListener) return;
    sel.addEventListener("change", function () {
      if (sel.value && sel.value !== slug) window.location.href = "/project/" + encodeURIComponent(sel.value);
    });
    function pull() {
      var n = doc.getElementById("proj-header-name");
      var txt = n && n.textContent && n.textContent !== "Loading…" ? n.textContent : slug;
      name.textContent = txt;
      var ic = doc.getElementById("proj-header-icon"), mi = head.querySelector(".ms-proj-icon");
      if (ic && ic.style.background) mi.style.background = ic.style.background;
      if (ic && ic.innerHTML) mi.innerHTML = ic.innerHTML;
      var il = doc.getElementById("proj-header-issues-link"), mil = head.querySelector(".ms-issues");
      if (il && !il.classList.contains("hidden") && il.getAttribute("href") !== "#") { mil.href = il.href; mil.hidden = false; }
      var ec = doc.getElementById("env-chip"), row = head.querySelector(".ms-envrow");
      if (ec && !ec.hidden && ec.textContent) {
        var chip = row.firstChild; chip.textContent = ec.textContent;
        if (ec.getAttribute("data-env")) chip.setAttribute("data-env", ec.getAttribute("data-env"));
        row.hidden = false;
      } else row.hidden = true;
    }
    pull();
    if (typeof MutationObserver !== "undefined") {
      var src = doc.getElementById("proj-header");
      if (src) new MutationObserver(pull).observe(src, { subtree: true, childList: true, characterData: true, attributes: true });
    }
    head._msSetProjects = function (list) {
      sel.innerHTML = list.map(function (p) {
        var v = String(p.project || "").split("/").pop();
        var l = p.name || v;
        return '<option value="' + v.replace(/"/g, "&quot;") + '"' + (v === slug ? " selected" : "") + ">" + String(l).replace(/&/g, "&amp;").replace(/</g, "&lt;") + "</option>";
      }).join("");
    };
  }

  function bind(parts, cs) {
    var live = parts.head.querySelector(".ms-live");
    var liveText = live.querySelector(".ms-live-text");
    var usage = parts.head.querySelector(".ms-usage");
    var ica = parts.head.querySelector(".ms-ica");
    syncProject(parts.head, document, parts.slug);
    function setChip(el, txt) { el.textContent = txt; el.hidden = !txt; }
    cs.subscribe(function (st) {
      if (typeof navigator !== "undefined" && navigator.onLine === false) { offline(true); } else { live.setAttribute("data-state", "live"); if (liveText) liveText.textContent = "Live"; }
      setChip(usage, usageText(st));
      setChip(ica, icaText(st));
      if (parts.slug && parts.head._msSetProjects && st && st.projects) parts.head._msSetProjects(st.projects);
      if (!parts.slug) { // no project in the URL: point Plan/Create at the first project
        var p = st && st.projects && st.projects[0] && st.projects[0].project;
        var s = p && String(p).split("/").pop();
        ["plan", "create"].forEach(function (t) {
          var a = parts.bar.querySelector('[data-tab="' + t + '"]');
          if (a && s) a.setAttribute("href", tabHref(t, s));
        });
      }
    });
    function offline(on) { // stale/offline indicator (#2940): cached snapshot is showing
      live.setAttribute("data-state", on ? "error" : "live");
      if (liveText) liveText.textContent = on ? "Offline · last snapshot" : "Live";
    }
    if (cs.onError) cs.onError(function () { offline(true); });
    window.addEventListener("offline", function () { offline(true); });
    if (typeof navigator !== "undefined" && navigator.onLine === false) offline(true);
  }

  function init() {
    var parts = build(document, window.location);
    function tryBind() {
      if (!window.commanderStatus) return false;
      bind(parts, window.commanderStatus);
      return true;
    }
    if (!tryBind()) window.addEventListener("load", tryBind);
  }

  if (typeof window !== "undefined" && typeof document !== "undefined" && document.body) {
    window.commanderMobileShell = { isDesktopOnly: isDesktopOnly, activeTab: activeTab, tabHref: tabHref, usageText: usageText, icaText: icaText };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
    else init();
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = { isDesktopOnly: isDesktopOnly, activeTab: activeTab, tabHref: tabHref, usageText: usageText, icaText: icaText, CSS: CSS };
  }
})();
