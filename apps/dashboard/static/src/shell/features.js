/* Commander feature flags — loaded from /api/environment (config.py). */

/** @type {{ signoff?: boolean, planning?: boolean } | null} */
let _features = null;
let _loadFailed = false;

export const FEATURES_NOTICE_ID = "features-unavailable-notice";

export function commanderFeatures() {
  return _features || {};
}

export function signoffEnabled() {
  return commanderFeatures().signoff === true;
}

export function planningEnabled() {
  return commanderFeatures().planning === true;
}

/** Fetch flags and hide disabled UI surfaces. */
export async function loadCommanderFeatures() {
  try {
    const res = await fetch("/api/environment", { cache: "no-store" });
    if (!res.ok) throw new Error(String(res.status));
    const data = await res.json();
    _features = data.features || {};
    _loadFailed = false;
  } catch {
    _features = { signoff: false, planning: false };
    _loadFailed = true;
  }
  const root = typeof window !== "undefined" ? window : globalThis;
  root._commanderFeatures = _features;
  applyFeatureFlags();
  applyFeaturesNotice();
  return _features;
}

function _hide(el) {
  if (!el) return;
  el.classList.add("hidden");
  el.setAttribute("aria-hidden", "true");
}

export function applyFeatureFlags() {
  if (!planningEnabled()) {
    _hide(document.getElementById("smgmt-plan-next-btn"));
  }
  if (!signoffEnabled()) {
    _hide(document.getElementById("snav-signoff"));
  }
}

/** Visible notice shown when /api/environment failed, instead of silently hiding sign-off. */
export function applyFeaturesNotice() {
  const existing = document.getElementById(FEATURES_NOTICE_ID);
  if (!_loadFailed) {
    if (existing && existing.remove) existing.remove();
    return;
  }
  if (existing) return;
  const el = document.createElement("div");
  el.id = FEATURES_NOTICE_ID;
  el.setAttribute("role", "alert");
  el.style.cssText =
    "padding:6px 12px;font-size:12px;background:#fef3c7;color:#92400e;border-bottom:1px solid #f59e0b";
  el.textContent =
    "Features unavailable: could not load /api/environment, so sign-off and planning controls are disabled. Reload to retry.";
  const body = document.body;
  if (body && body.insertBefore) body.insertBefore(el, body.firstChild);
}
