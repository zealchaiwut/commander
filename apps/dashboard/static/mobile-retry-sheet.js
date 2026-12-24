/* Mobile Retry bottom sheet (issue #2935), design ref: M-Retry.html. Mobile only (<768px).
 * Opened by mobile-run.js via window.commanderRetrySheet.open(ctx) with
 * ctx = {issue, sprint, runId, repo, row:{title, reason, failedStep}} taken from the shared run snapshot,
 * so the failure reason needs no extra fetch. Retry posts to the existing
 * POST /api/sprints/{label}/retry-child; Move to backlog uses POST /api/issues/{n}/sprint-label.
 * No timers or polling are added: after a change the shared snapshot is force-refreshed once. */
(function () {
  "use strict";

  var FOCUSABLE = 'a[href],button:not([disabled]),input:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  /* sprint-1043 -> "1043.1"; sprint-1043.2 -> "1043.3" */
  function childLabel(label) {
    var m = /^sprint-(\d+)(?:\.(\d+))?$/.exec(label || "");
    return m ? m[1] + "." + (m[2] ? Number(m[2]) + 1 : 1) : "";
  }
  function modeToApi(mode) { return mode === "whole" ? "ticket" : "step"; }
  function buildBody(repo, issue, mode, note) {
    var b = { project: repo, tickets: [Number(issue)], mode: modeToApi(mode) };
    var n = String(note || "").trim();
    if (n) b.note = n;
    return b;
  }
  function issueUrl(repo, issue) { return "https://github.com/" + repo + "/issues/" + issue; }

  /* Next focus target when Tab/Shift+Tab is pressed inside the sheet; null = let the browser move focus. */
  function trapTarget(items, active, shift) {
    if (!items.length) return null;
    var first = items[0], last = items[items.length - 1], i = items.indexOf(active);
    if (i === -1) return shift ? last : first;
    if (shift && active === first) return last;
    if (!shift && active === last) return first;
    return null;
  }

  function sheetHtml(ctx, st) {
    var row = ctx.row || {}, pm = /^(coder|tester) · /.exec(row.reason || ""), step = row.failedStep || (pm && pm[1]) || "tester", child = childLabel(ctx.sprint);
    var reason = String(row.reason || "").trim() || "Step failed";
    return '<div class="mrs-scrim" data-ref="m.retry-scrim" aria-hidden="true"></div>' +
      '<section data-ref="m.retry-sheet" class="mrs-sheet" role="dialog" aria-modal="true" aria-label="Retry ticket ' + esc(ctx.issue) + '">' +
      '<div class="mrs-handle"></div>' +
      '<div class="mrs-row"><div class="mrs-grow"><div class="mrs-row"><span class="mrs-chip">Failed at ' + esc(step) + '</span>' +
      '<span class="mrs-mono mrs-dim">#' + esc(ctx.issue) + '</span></div>' +
      '<h2 class="mrs-h">' + esc(row.title || "Ticket #" + ctx.issue) + '</h2></div>' +
      '<button type="button" class="mrs-x" data-act="close" aria-label="Close"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg></button></div>' +
      '<div data-ref="m.retry-why" class="mrs-why"><div class="mrs-lbl">WHY IT FAILED</div><div class="mrs-reason mrs-mono">' + esc(reason) + '</div></div>' +
      '<fieldset data-ref="m.retry-mode" class="mrs-mode"><legend class="mrs-lbl">RETRY AS</legend>' +
      '<label class="mrs-opt' + (st.mode === "tester" ? " on" : "") + '"><input type="radio" name="mrs-mode" value="tester"' + (st.mode === "tester" ? " checked" : "") + '><span><b>Tester step only</b><br><span class="mrs-dim2">Keep the coder\'s branch; re-test and fix</span></span></label>' +
      '<label class="mrs-opt' + (st.mode === "whole" ? " on" : "") + '"><input type="radio" name="mrs-mode" value="whole"' + (st.mode === "whole" ? " checked" : "") + '><span><b>Whole ticket</b><br><span class="mrs-dim2">Reset branch; coder → tester again</span></span></label></fieldset>' +
      '<label class="mrs-block"><span class="mrs-lbl">NOTE FOR THE AGENT (OPTIONAL)</span><textarea class="mrs-note" rows="2"></textarea></label>' +
      '<div data-ref="m.retry-actions" class="mrs-actions"><div class="mrs-err" role="alert" hidden></div>' +
      '<button type="button" class="mrs-btn mrs-pri" data-act="retry">Retry in Sprint ' + esc(child) + '</button>' +
      '<div class="mrs-row"><a class="mrs-btn mrs-grow" data-act="edit" href="' + esc(issueUrl(ctx.repo, ctx.issue)) + '" target="_blank" rel="noopener">Edit spec</a>' +
      '<button type="button" class="mrs-btn mrs-grow" data-act="backlog">Move to backlog</button></div>' +
      '<div class="mrs-dim2 mrs-center">Starts when Sprint ' + esc(String(ctx.sprint || "").replace(/^sprint-/, "").split(".")[0]) + ' finishes.</div></div></section>';
  }

  var CSS = ".mrs-root{display:none}@media (max-width:767px){" +
    ".mrs-root{display:block;position:fixed;inset:0;z-index:2000;font:14px/1.4 Inter,system-ui,sans-serif;color:#18181b}.mrs-root[hidden]{display:none}" +
    ".mrs-scrim{position:absolute;inset:0;background:rgba(24,24,27,.45)}" +
    ".mrs-sheet{position:absolute;left:0;right:0;bottom:0;max-height:92vh;overflow-y:auto;background:#fff;border-radius:20px 20px 0 0;padding:8px 16px calc(30px + env(safe-area-inset-bottom,0px));display:flex;flex-direction:column;gap:14px;box-sizing:border-box}" +
    ".mrs-handle{width:40px;height:5px;border-radius:3px;background:#d4d4d8;margin:0 auto 4px}" +
    ".mrs-row{display:flex;align-items:center;gap:8px;min-width:0}.mrs-grow{flex:1;min-width:0}" +
    ".mrs-chip{font-size:11px;font-weight:600;padding:3px 8px;border-radius:999px;background:#fee2e2;color:#991b1b;white-space:nowrap}" +
    ".mrs-mono{font-family:ui-monospace,Menlo,monospace}.mrs-dim{color:#71717a;font-size:13px}.mrs-dim2{font-size:13px;color:#52525b}.mrs-center{text-align:center;font-size:12px}" +
    ".mrs-h{margin:8px 0 0;font-size:17px;line-height:1.35}" +
    ".mrs-x{width:44px;height:44px;margin:-6px -10px 0 0;display:grid;place-items:center;color:#52525b;background:none;border:0;cursor:pointer}" +
    ".mrs-why{background:#fafafa;border:1px solid #f0f0f2;border-radius:12px;padding:12px 14px}" +
    ".mrs-lbl{font-size:12px;font-weight:700;color:#52525b;letter-spacing:.04em;padding:0}" +
    ".mrs-reason{font-size:11.5px;line-height:1.65;margin-top:6px;color:#b91c1c;white-space:pre-wrap;overflow-wrap:anywhere}" +
    ".mrs-mode{border:0;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}.mrs-mode legend{margin-bottom:8px}" +
    ".mrs-opt{display:flex;gap:12px;align-items:flex-start;padding:12px 14px;border:1px solid #e4e4e7;border-radius:12px;cursor:pointer;min-height:44px;box-sizing:border-box}" +
    ".mrs-opt.on{border-color:#18181b;box-shadow:inset 0 0 0 1px #18181b}.mrs-opt input{margin:3px 0 0;width:18px;height:18px}" +
    ".mrs-block{display:block}.mrs-note{display:block;width:100%;box-sizing:border-box;margin-top:6px;border:1px solid #d4d4d8;border-radius:10px;padding:10px;font:14px Inter,system-ui,sans-serif}" +
    ".mrs-actions{display:flex;flex-direction:column;gap:8px}" +
    ".mrs-btn{font:600 15px Inter,system-ui,sans-serif;min-height:48px;padding:0 14px;border-radius:12px;border:1px solid #d4d4d8;background:#fff;color:#18181b;display:inline-flex;align-items:center;justify-content:center;cursor:pointer;box-sizing:border-box;text-decoration:none;white-space:nowrap}" +
    ".mrs-pri{background:#18181b;border-color:#18181b;color:#fff}.mrs-btn[disabled]{opacity:.5}" +
    ".mrs-err{color:#b91c1c;font-size:13px}.mrs-err[hidden]{display:none}}" +
    "body.mrs-lock{overflow:hidden}";

  function create(win, doc) {
    var st = null, root = null, opener = null, styled = false, prevOverflow = "";
    var cs = function () { return win.commanderStatus; };

    function isMobile() { return !win.matchMedia || win.matchMedia("(max-width:767px)").matches; }
    function q(sel) { return root && root.querySelector(sel); }
    function items() { return root ? Array.prototype.slice.call(root.querySelectorAll(FOCUSABLE)) : []; }
    function setErr(msg) { var e = q(".mrs-err"); if (e) { e.textContent = msg || ""; e.hidden = !msg; } }
    function setBusy(b) {
      st.pending = b;
      ["retry", "backlog"].forEach(function (a) { var el = q('[data-act="' + a + '"]'); if (el) el.disabled = b; });
    }
    function readForm() {
      var c = q('input[name="mrs-mode"]:checked');
      if (c) st.mode = c.value;
      var n = q(".mrs-note"); if (n) st.note = n.value;
    }
    function refresh() {
      var c = cs();
      if (c && c.dispatchRunCached && st && st.ctx.runId) { try { c.dispatchRunCached(st.ctx.runId, { force: true }); } catch (e) { /* poller catches up */ } }
    }

    function close() {
      if (!root) return;
      doc.removeEventListener("keydown", onKey, true);
      root.remove ? root.remove() : root.parentNode && root.parentNode.removeChild(root);
      root = null; st = null;
      doc.body.classList.remove("mrs-lock");
      doc.body.style.overflow = prevOverflow;
      var o = opener; opener = null;
      if (o && o.focus) o.focus();
    }

    function onKey(ev) {
      if (!root) return;
      if (ev.key === "Escape") { ev.preventDefault(); close(); return; }
      if (ev.key !== "Tab") return;
      var t = trapTarget(items(), doc.activeElement, ev.shiftKey);
      if (t) { ev.preventDefault(); t.focus(); }
    }

    function post(url, body) {
      var w = win.commanderMobileToken ? win.commanderMobileToken.write : win.fetch.bind(win);
      return w(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
        .then(function (r) {
          if (r.ok) return r;
          return r.json().then(function (j) { return j; }, function () { return null; }).then(function (j) {
            var d = j && j.detail, msg = typeof d === "string" ? d : d && d.error ? d.error : "HTTP " + r.status;
            throw new Error(msg);
          });
        });
    }

    function submitRetry() {
      if (!st || st.pending) return Promise.resolve(false);
      readForm(); setErr(""); setBusy(true);
      var c = st.ctx;
      return post("/api/sprints/" + encodeURIComponent(c.sprint) + "/retry-child", buildBody(c.repo, c.issue, st.mode, st.note))
        .then(function () { refresh(); close(); return true; })
        .catch(function (e) { if (!st) return false; setBusy(false); setErr("Could not retry: " + (e && e.message ? e.message : e)); return false; });
    }

    function submitBacklog() {
      if (!st || st.pending) return Promise.resolve(false);
      readForm(); setErr(""); setBusy(true);
      var c = st.ctx;
      return post("/api/issues/" + encodeURIComponent(c.issue) + "/sprint-label", { sprint_label: "backlog", project: c.repo })
        .then(function () { refresh(); close(); return true; })
        .catch(function (e) { if (!st) return false; setBusy(false); setErr("Could not move to backlog: " + (e && e.message ? e.message : e)); return false; });
    }

    function open(ctx) {
      if (!ctx || !isMobile()) return null;
      if (root) close();
      if (!styled) { var s = doc.createElement("style"); s.textContent = CSS; doc.head.appendChild(s); styled = true; }
      st = { ctx: ctx, mode: "tester", note: "", pending: false };
      opener = doc.activeElement;
      root = doc.createElement("div");
      root.className = "mrs-root ms-keep";
      root.setAttribute("data-ref", "m.retry");
      root.innerHTML = sheetHtml(ctx, st);
      doc.body.appendChild(root);
      prevOverflow = doc.body.style.overflow;
      doc.body.style.overflow = "hidden";
      doc.body.classList.add("mrs-lock");
      doc.addEventListener("keydown", onKey, true);
      root.addEventListener("click", function (ev) {
        var t = ev.target.closest && ev.target.closest("[data-act],[data-ref='m.retry-scrim']");
        if (!t) return;
        var a = t.getAttribute("data-act");
        if (a === "close" || t.getAttribute("data-ref") === "m.retry-scrim") close();
        else if (a === "retry") submitRetry();
        else if (a === "backlog") submitBacklog();
      });
      root.addEventListener("change", function (ev) {
        if (ev.target && ev.target.name === "mrs-mode") {
          readForm();
          Array.prototype.forEach.call(root.querySelectorAll(".mrs-opt"), function (l) {
            var i = l.querySelector("input"); l.classList.toggle("on", !!(i && i.checked));
          });
        }
      });
      var f = items();
      var first = q('input[name="mrs-mode"]:checked') || f[0];
      if (first && first.focus) first.focus();
      return root;
    }

    return { open: open, close: close, submitRetry: submitRetry, submitBacklog: submitBacklog,
      state: function () { return st; } };
  }

  var api = { create: create, childLabel: childLabel, modeToApi: modeToApi, buildBody: buildBody,
    trapTarget: trapTarget, sheetHtml: sheetHtml, issueUrl: issueUrl, CSS: CSS };
  if (typeof window !== "undefined" && typeof document !== "undefined" && document.querySelector) {
    window.commanderRetrySheet = create(window, document);
  }
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
