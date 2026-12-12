/**
 * Page-level preflight cache (#2851). One batch request per page load serves
 * every sprint card; results are reused for 60 s.
 */
export const PREFLIGHT_TTL_MS = 60000;
let _entry = null; // { repo, key, at, promise }

export function preflightCacheClear() { _entry = null; }

/** Prime the cache with one batch request for all labels. */
export function preflightPrime(labels, repo, fetchFn = globalThis.fetch, now = Date.now()) {
  const key = [...labels].sort().join(",");
  if (_entry && _entry.repo === repo && now - _entry.at < PREFLIGHT_TTL_MS
      && labels.every((l) => _entry.labels.has(l))) return _entry.promise;
  const promise = fetchFn(
    `/api/preflight-batch?project=${encodeURIComponent(repo)}&labels=${encodeURIComponent(labels.join(","))}`)
    .then((r) => { if (!r.ok) throw new Error(`preflight ${r.status}`); return r.json(); });
  _entry = { repo, key, at: now, labels: new Set(labels), promise };
  promise.catch(() => { if (_entry && _entry.promise === promise) _entry = null; });
  return promise;
}

/** Preflight payload for one sprint, from the shared page-level request. */
export async function preflightFor(label, repo, fetchFn = globalThis.fetch) {
  if (_entry && _entry.repo === repo && Date.now() - _entry.at < PREFLIGHT_TTL_MS
      && _entry.labels.has(label)) {
    return _entry.promise.then((m) => _unwrap(m, label));
  }
  // Unprimed lookup (not part of a page render): plain single-sprint request.
  return fetchFn(
    `/api/sprints/${encodeURIComponent(label)}/preflight?project=${encodeURIComponent(repo)}`)
    .then((r) => { if (!r.ok) throw new Error(`preflight ${r.status}`); return r.json(); });
}

function _unwrap(map, label) {
  const v = map && map[label];
  if (!v || v.error) throw new Error(`preflight ${v ? v.error : "missing"}`);
  return v;
}
