/* Mobile API-token prompt + 401/403 handling (issue #2936). Mobile only (<768px) UI; logic is viewport-agnostic.
 * Design ref: M-Retry.html > m.retry-sheet (bottom-sheet pattern for write actions in canvas-mobile.md;
 * the mobile canvas has no dedicated token artboard, so the prompt reuses the sheet style).
 * window.commanderMobileToken.write(url, init) wraps ONLY write calls (POST/PUT/PATCH/DELETE) made by the mobile
 * screens. Reads/polling never touch it, so they never prompt. It does not poll or cache; it just calls fetch.
 * Token lives in localStorage under TOKEN_KEY (same key routers/auth.py reads), and is sent only in the
 * Authorization header. It is never put in a URL or in DOM text (the input value is cleared on close). */
(function () {
  "use strict";
  var TOKEN_KEY = "commander_api_token";
  var MSG_MISSING = "API token missing. Add your token to make changes.";
  var MSG_INVALID = "API token invalid. Enter a valid token and try again.";

  var CSS = ".mtk-root{display:none}@media (max-width:767px){.mtk-root{display:block;position:fixed;inset:0;z-index:2100;font:14px/1.4 Inter,system-ui,sans-serif;color:#18181b}" +
    ".mtk-scrim{position:absolute;inset:0;background:rgba(24,24,27,.45)}" +
    ".mtk-sheet{position:absolute;left:0;right:0;bottom:0;background:#fff;border-radius:20px 20px 0 0;padding:8px 16px calc(30px + env(safe-area-inset-bottom,0px));display:flex;flex-direction:column;gap:12px;box-sizing:border-box}" +
    ".mtk-handle{width:40px;height:5px;border-radius:3px;background:#d4d4d8;margin:0 auto 4px}.mtk-h{margin:0;font-size:17px}.mtk-p{margin:0;color:#52525b;font-size:13px}" +
    ".mtk-in{width:100%;box-sizing:border-box;min-height:48px;border:1px solid #d4d4d8;border-radius:10px;padding:10px;font:16px ui-monospace,Menlo,monospace}" +
    ".mtk-btn{font:600 15px Inter,system-ui,sans-serif;min-height:48px;border-radius:12px;border:1px solid #d4d4d8;background:#fff;color:#18181b;cursor:pointer}" +
    ".mtk-note{margin:0;color:#b91c1c;font-size:13px;font-weight:600}.mtk-note[hidden]{display:none}.mtk-pri{background:#18181b;border-color:#18181b;color:#fff}}";

  function create(win, doc) {
    var pending = null;

    function store() { try { return win.localStorage || null; } catch (e) { return null; } }
    function getToken() { var s = store(); try { return (s && s.getItem(TOKEN_KEY)) || ""; } catch (e) { return ""; } }
    function setToken(t) { var s = store(); try { if (s) s.setItem(TOKEN_KEY, t); } catch (e) { /* ignore */ } }
    function clearToken() { var s = store(); try { if (s) s.removeItem(TOKEN_KEY); } catch (e) { /* ignore */ } }

    /* Resolves with the entered token, or "" when cancelled. One prompt at a time. */
    function prompt(notice) {
      if (pending) return pending;
      pending = new Promise(function (resolve) {
        if (!doc || !doc.createElement) { resolve(""); return; }
        if (!doc.getElementById("mtk-style")) { var s = doc.createElement("style"); s.id = "mtk-style"; s.textContent = CSS; doc.head.appendChild(s); }
        var root = doc.createElement("div");
        root.className = "mtk-root";
        root.setAttribute("data-ref", "m.token-prompt");
        root.innerHTML = '<div class="mtk-scrim" data-act="cancel"></div>' +
          '<section class="mtk-sheet" role="dialog" aria-modal="true" aria-label="API token required"><div class="mtk-handle"></div>' +
          '<h2 class="mtk-h">API token required</h2><p class="mtk-p">Enter your COMMANDER_API_TOKEN to continue. It is stored on this device only.</p><p class="mtk-note" role="alert"' + (notice ? "" : " hidden") + '></p>' +
          '<input class="mtk-in" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="API token">' +
          '<button type="button" class="mtk-btn mtk-pri" data-act="save">Save</button>' +
          '<button type="button" class="mtk-btn" data-act="cancel">Cancel</button></section>';
        doc.body.appendChild(root);
        var input = root.querySelector(".mtk-in");
        var note = root.querySelector(".mtk-note");
        if (note && notice) note.textContent = notice;
        function done(v) {
          if (input) input.value = "";
          if (root.remove) root.remove(); else if (root.parentNode) root.parentNode.removeChild(root);
          pending = null; resolve(v);
        }
        root.addEventListener("click", function (ev) {
          var t = ev.target.closest && ev.target.closest("[data-act]");
          if (!t) return;
          if (t.getAttribute("data-act") === "save") done(String(input.value || "").trim()); else done("");
        });
        root.addEventListener("keydown", function (ev) {
          if (ev.key === "Escape") done("");
          else if (ev.key === "Enter") done(String(input.value || "").trim());
        });
        if (input && input.focus) input.focus();
      });
      return pending;
    }

    function send(url, init, token) {
      var i = Object.assign({}, init || {});
      var h = new win.Headers(i.headers || undefined);
      h.set("Authorization", "Bearer " + token);
      i.headers = h;
      return win.fetch(url, i);
    }

    function fail(msg) { var e = new Error(msg); e.tokenError = true; return e; }

    /* Resolves with the Response; rejects with Error("Token missing"|"Token invalid") for token problems. */
    function write(url, init) {
      var token = getToken();
      var go = token ? Promise.resolve(token) : prompt().then(function (t) {
        if (!t) throw fail(MSG_MISSING);
        setToken(t);
        return t;
      });
      return go.then(function (t) {
        return send(url, init, t);
      }).then(function (r) {
        if (!(r && (r.status === 401 || r.status === 403))) return r;
        clearToken();
        /* Invalid token: reopen the prompt with the message; on Save retry exactly once. */
        return prompt(MSG_INVALID).then(function (t2) {
          if (!t2) throw fail(MSG_INVALID);
          setToken(t2);
          return send(url, init, t2).then(function (r2) {
            if (r2 && (r2.status === 401 || r2.status === 403)) { clearToken(); throw fail(MSG_INVALID); }
            return r2;
          });
        });
      });
    }

    return { write: write, getToken: getToken, clearToken: clearToken, prompt: prompt };
  }

  var api = { create: create, TOKEN_KEY: TOKEN_KEY, MSG_MISSING: MSG_MISSING, MSG_INVALID: MSG_INVALID, CSS: CSS };
  if (typeof window !== "undefined" && typeof document !== "undefined" && document.querySelector) {
    window.commanderMobileToken = create(window, document);
  }
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
