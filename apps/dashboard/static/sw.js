/* Commander service worker (issue #2940). Precaches the app shell; serves the last good
 * /api/status snapshot (network-first) when offline. Only same-origin GETs are ever handled:
 * writes (POST/PUT/PATCH/DELETE) and requests carrying credentials pass straight to the network,
 * so tokens never enter the cache. Bump VERSION to roll caches; activate deletes old ones. */
var VERSION = "v1";
var SHELL_CACHE = "commander-shell-" + VERSION;
var DATA_CACHE = "commander-data-" + VERSION;
var SHELL = [
  "/",
  "/static/mobile-shell.js",
  "/static/pwa-register.js",
  "/static/theme-init.js",
  "/static/css/tokens.css",
  "/static/dist/bundle.js",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png"
];
var SNAPSHOT_PATHS = ["/api/status", "/api/overview/attention"];

self.addEventListener("install", function (e) {
  e.waitUntil(caches.open(SHELL_CACHE).then(function (c) {
    return Promise.all(SHELL.map(function (u) { return c.add(u).catch(function () { /* best effort */ }); }));
  }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener("activate", function (e) {
  e.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) {
      return k.indexOf("commander-") === 0 && k !== SHELL_CACHE && k !== DATA_CACHE;
    }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

function networkFirst(req, cacheName) {
  return fetch(req).then(function (res) {
    if (res && res.ok) { var copy = res.clone(); caches.open(cacheName).then(function (c) { c.put(req, copy); }); }
    return res;
  }).catch(function () {
    return caches.match(req, { cacheName: cacheName }).then(function (hit) {
      return hit || Response.error();
    });
  });
}

self.addEventListener("fetch", function (e) {
  var req = e.request;
  if (req.method !== "GET") return;                       // never intercept writes
  if (req.headers.has("Authorization")) return;           // never cache credentialed requests
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (SNAPSHOT_PATHS.indexOf(url.pathname) !== -1) {      // poller keeps hitting the network when online
    e.respondWith(networkFirst(req, DATA_CACHE));
    return;
  }
  if (req.mode === "navigate" && url.pathname === "/") {
    e.respondWith(fetch(req).catch(function () { return caches.match("/", { cacheName: SHELL_CACHE }); }));
    return;
  }
  if (url.pathname.indexOf("/static/") === 0) {
    e.respondWith(fetch(req).then(function (res) {
      if (res && res.ok) { var copy = res.clone(); caches.open(SHELL_CACHE).then(function (c) { c.put(req, copy); }); }
      return res;
    }).catch(function () {
      return caches.match(req, { cacheName: SHELL_CACHE, ignoreSearch: true }).then(function (hit) { return hit || Response.error(); });
    }));
  }
});

/* Web Push (issue #2984): show the notification and open its deep link on click. */
self.addEventListener("push", function (e) {
  var d = {};
  try { d = e.data ? e.data.json() : {}; } catch (err) { d = { body: e.data && e.data.text() }; }
  e.waitUntil(self.registration.showNotification(d.title || "Commander", {
    body: d.body || "", data: { url: d.url || "/" }, icon: "/static/icons/icon-192.png"
  }));
});

self.addEventListener("notificationclick", function (e) {
  e.notification.close();
  var url = (e.notification.data && e.notification.data.url) || "/";
  e.waitUntil(self.clients.openWindow(url));
});
