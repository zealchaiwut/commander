/* Banner derivation from individual checks (issue #2846). */
(function (root) {
  var OK = { ok: 1 };
  var BAD = { warn: 1, degraded: 1, expired: 1, missing: 1, down: 1, timeout: 1, critical: 1 };
  function deriveBanner(checks, order) {
    var names = order || Object.keys(checks || {});
    var anyBad = false, anyUnknown = false;
    names.forEach(function (n) {
      var s = ((checks || {})[n] || {}).status;
      if (BAD[s]) anyBad = true;
      else if (!OK[s]) anyUnknown = true;
    });
    if (anyBad) return { status: 'degraded', text: 'Degraded — some checks warning or failing' };
    if (anyUnknown || !names.length) return { status: 'unknown', text: 'Checking — some checks have not run yet. Use Run checks.' };
    return { status: 'ok', text: 'All systems operational' };
  }
  function sizeSuggestion(bySize, size) {
    var row = (bySize || {})[size] || {};
    if (!(row.count > 0) || row.avg_minutes == null) return { insufficient: false, avg: null };
    if (size === 'XL') {
      var l = (bySize || {}).L || {};
      if (l.count > 0 && l.avg_minutes != null && row.avg_minutes < l.avg_minutes) return { insufficient: true, avg: row.avg_minutes };
    }
    return { insufficient: false, avg: row.avg_minutes };
  }
  var api = { deriveBanner: deriveBanner, sizeSuggestion: sizeSuggestion };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else Object.assign(root, api);
})(typeof window !== 'undefined' ? window : globalThis);
