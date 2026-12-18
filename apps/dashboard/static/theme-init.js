/* Shared theme resolver (issue #2846). Honours the Global settings Theme
 * (stored per project as settings:<slug>:theme, or globally as "theme"). */
(function (root) {
  function pick(storage) {
    var v = null;
    try {
      v = storage.getItem('theme');
      if (!v) {
        for (var i = 0; i < storage.length; i++) {
          var k = storage.key(i);
          if (/^settings:.*:theme$/.test(k)) { v = storage.getItem(k); if (v) break; }
        }
      }
    } catch (_) {}
    return v || 'dark';
  }
  function resolveTheme(storage, prefersDark) {
    var v = pick(storage);
    if (v === 'system') return prefersDark ? 'dark' : 'light';
    return v === 'light' ? 'light' : 'dark';
  }
  function applyTheme() {
    var dark = false;
    try { dark = window.matchMedia('(prefers-color-scheme: dark)').matches; } catch (_) {}
    var t = resolveTheme(window.localStorage, dark);
    document.documentElement.setAttribute('data-theme', t);
    document.documentElement.classList.toggle('theme-light', t === 'light');
    return t;
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = { resolveTheme: resolveTheme };
  else { root.resolveTheme = resolveTheme; try { applyTheme(); } catch (_) {} }
})(typeof window !== 'undefined' ? window : globalThis);
