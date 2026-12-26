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
  var MSG_MISSING = "Token missing";
  var MSG_INVALID = "Token invalid";

  var CSS = ".mtk-root{position:fixed;inset:0;z-index:2100;font:14px/1.4 Inter,system-ui,sans-serif;color:#18181b;display:flex;align-items:center;justify-content:center}" +
    ".mtk-scrim{position:absolute;inset:0;background:rgba(24,24,27,.45)}" +
    ".mtk-sheet{position:relative;width:min(420px,calc(100vw - 32px));background:#fff;border-radius:12px;padding:20px;display:flex;flex-direction:column;gap:12px;box-sizing:border-box;box-shadow:0 12px 40px rgba(0,0,0,.25)}" +
    ".mtk-handle{display:none}.mtk-h{margin:0;font-size:17px}.mtk-p{margin:0;color:#52525b;font-size:13px}" +
    ".mtk-err{margin:0;color:#b91c1c;font-size:13px}.mtk-err:empty{display:none}" +
    ".mtk-in{width:100%;box-sizing:border-box;min-height:40px;border:1px solid #d4d4d8;border-radius:8px;padding:8px 10px;font:14px ui-monospace,Menlo,monospace}" +
    ".mtk-btn{font:600 14px Inter,system-ui,sans-serif;min-height:40px;border-radius:8px;border:1px solid #d4d4d8;background:#fff;color:#18181b;cursor:pointer}" +
    ".mtk-pri{background:#18181b;border-color:#18181b;color:#fff}" +
    "@media (max-width:767px){.mtk-root{display:block}.mtk-sheet{position:absolute;left:0;right:0;bottom:0;width:auto;border-radius:20px 20px 0 0;padding:8px 16px calc(30px + env(safe-area-inset-bottom,0px));box-shadow:none}" +
    ".mtk-handle{display:block;width:40px;height:5px;border-radius:3px;background:#d4d4d8;margin:0 auto 4px}.mtk-in{min-height:48px;font-size:16px;border-radius:10px;padding:10px}.mtk-btn{min-height:48px;font-size:15px;border-radius:12px}}";

  function create(win, doc) {
    var pending = null;

    function store() { try { return win.localStorage || null; } catch (e) { return null; } }
    function getToken() { var s = store(); try { return (s && s.getItem(TOKEN_KEY)) || ""; } catch (e) { return ""; } }
    function setToken(t) { var s = store(); try { if (s) s.setItem(TOKEN_KEY, t); } catch (e) { /* ignore */ } }
    function clearToken() { var s = store(); try { if (s) s.removeItem(TOKEN_KEY); } catch (e) { /* ignore */ } }

    /* Resolves with the entered token, or "" when cancelled. One prompt at a time. */
    function prompt(verify) {
      if (pending) return pending;
      pending = new Promise(function (resolve) {
        if (!doc || !doc.createElement) { resolve(""); return; }
        if (!doc.getElementById("mtk-style")) { var s = doc.createElement("style"); s.id = "mtk-style"; s.textContent = CSS; doc.head.appendChild(s); }
        var root = doc.createElement("div");
        root.className = "mtk-root ms-keep";
        root.setAttribute("data-ref", "m.token-prompt");
        root.innerHTML = '<div class="mtk-scrim" data-act="cancel"></div>' +
          '<section class="mtk-sheet" role="dialog" aria-modal="true" aria-label="API token required"><div class="mtk-handle"></div>' +
          '<h2 class="mtk-h">API token required</h2><p class="mtk-p">Enter the Commander API token to continue. It is stored on this device only.</p>' +
          '<p class="mtk-err" role="alert"></p>' +
          '<input class="mtk-in" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="API token">' +
          '<button type="button" class="mtk-btn mtk-pri" data-act="save">Save and continue</button>' +
          '<button type="button" class="mtk-btn" data-act="cancel">Cancel</button></section>';
        doc.body.appendChild(root);
        var bs = doc.body.style, prevOverflow = bs ? bs.overflow : ""; if (bs) bs.overflow = "hidden"; if (doc.body.classList) doc.body.classList.add("mtk-lock");
        var input = root.querySelector(".mtk-in");
        var errEl = root.querySelector(".mtk-err");
        var busy = false;
        function done(v) {
          if (input) input.value = "";
          if (bs) bs.overflow = prevOverflow; if (doc.body.classList) doc.body.classList.remove("mtk-lock");
          if (root.remove) root.remove(); else if (root.parentNode) root.parentNode.removeChild(root);
          pending = null; resolve(v);
        }
        function submit() {
          var v = String(input.value || "").trim();
          if (!v || busy) return;
          if (!verify) { done(v); return; }
          busy = true;
          Promise.resolve(verify(v)).then(function (ok) {
            busy = false;
            if (ok) done(v);
            else { input.value = ""; if (errEl) errEl.textContent = MSG_INVALID; if (input.focus) input.focus(); }
          }, function () { busy = false; if (errEl) errEl.textContent = MSG_INVALID; });
        }
        root.addEventListener("click", function (ev) {
          var t = ev.target.closest && ev.target.closest("[data-act]");
          if (!t) return;
          if (t.getAttribute("data-act") === "save") submit(); else done("");
        });
        root.addEventListener("keydown", function (ev) {
          if (ev.key === "Escape") done("");
          else if (ev.key === "Enter") submit();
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
      return (win.fetch.__raw || win.fetch)(url, i);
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
        if (r && (r.status === 401 || r.status === 403)) { clearToken(); throw fail(MSG_INVALID); }
        return r;
      });
    }

    function setTokenValue(t) { setToken(t); }

    /* Desktop + shared: wraps window.fetch so ANY write to /api/ that answers 401 opens the token dialog, then
     * re-sends the same request once with the entered token. A wrong token shows "Token invalid" in the dialog
     * and is not stored. Cancel rejects with Error("API token required") so no caller shows a raw 401. */
    function isApiWrite(u, init) {
      var m = String((init && init.method) || (u && typeof u === "object" && u.method) || "GET").toUpperCase();
      if (m === "GET" || m === "HEAD" || m === "OPTIONS") return false;
      var us = typeof u === "string" ? u : (u && (u.url || u.href)) || "";
      try { var a = new win.URL(us, win.location.href); return a.origin === win.location.origin && a.pathname.indexOf("/api/") === 0; } catch (e) { return false; }
    }
    function install() {
      var inner = win.fetch;
      if (!inner || inner.__mtkGate) return;
      var gated = function (u, init) {
        if (!isApiWrite(u, init)) return inner.call(this, u, init);
        var self = this;
        var spare = (u && typeof u === "object" && typeof u.clone === "function") ? u.clone() : u;
        return inner.call(self, u, init).then(function (r) {
          if (!r || r.status !== 401) return r;
          function retry(t) {
            var i = Object.assign({}, init || {});
            var h = new win.Headers(i.headers || (spare && spare.headers) || undefined);
            h.set("Authorization", "Bearer " + t);
            i.headers = h;
            var req = (spare && typeof spare.clone === "function") ? spare.clone() : spare;
            return inner.call(self, req, i);
          }
          var final = null;
          return prompt(function (t) {
            return retry(t).then(function (r2) {
              if (r2 && r2.status === 401) return false;
              final = r2; setToken(t); return true;
            });
          }).then(function (t) {
            if (t && final) return final;
            throw fail("API token required");
          });
        });
      };
      gated.__mtkGate = true;
      gated.__raw = inner;
      win.fetch = gated;
    }

    return { write: write, getToken: getToken, setToken: setTokenValue, clearToken: clearToken, prompt: prompt, install: install, hasToken: function () { return !!getToken(); } };
  }

  var api = { create: create, TOKEN_KEY: TOKEN_KEY, MSG_MISSING: MSG_MISSING, MSG_INVALID: MSG_INVALID, CSS: CSS };
  if (typeof window !== "undefined" && typeof document !== "undefined" && document.querySelector) {
    window.commanderMobileToken = create(window, document);
    window.commanderMobileToken.install();
  }
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
