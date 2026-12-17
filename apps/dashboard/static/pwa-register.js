/* Registers the service worker only in a secure context (issue #2940). On plain HTTP (PRD over
 * Tailscale) nothing is attempted and nothing is logged. */
(function () {
  "use strict";
  if (!window.isSecureContext || !("serviceWorker" in navigator)) return;
  window.addEventListener("load", function () {
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(function () { /* silent */ });
  });
})();
