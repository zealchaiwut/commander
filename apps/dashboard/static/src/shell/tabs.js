/* Shell tab routing (issue #797 extraction).
 *
 * switchTab, dropdown helpers, keyboard nav, and popstate deep-link handler.
 * Cross-module globals live on window from project.html inline scripts.
 */
/* global _slug, _activeTab, _cachedFullRepo, _sprintMgmtLoaded,
          loadSprintMgmt, loadTickets, _smgmtArInit, _smgmtArStartTicker,
          _smgmtLivePollId, _smgmtLogPollId, deployTabDestroy,
          deployTabInit,
          projSettingsInit, settingsInitValues, settingsPopulateRepos,
          globalSettingsLoad, _bcInitTab, _lpRenderBc, _deepLinkSprintSubView,
          _applyDeepLinkSubView, _smgmtSavedSubView, _smgmtShowSubView, _histLoadLedger,
          _globalSettingsLinkActive, _evlState, parseUrl, _arTickerId, _arInterval,
          _deepLinkView, _deepLinkFilter */
import { syncTopTabs, projNavTop, setDeepLink } from "./nav.js";

// Maps each dropdown group to its child tab ids so the roving tabindex
// can assign tabIndex=0 to the group trigger without relying on .active class
// state being set first (fixes issue #1175).
const _GROUP_CHILDREN = {
  more: ["tickets", "deploy", "bulk-create", "settings"],
};

/**
 * Compute roving tabindex assignments for the top-level tab strip.
 * Returns an object mapping each top-level key to 0 (Tab-reachable) or -1.
 * Exactly one key gets 0 unless onGlobalSettings is true (strip is hidden).
 */
export function computeRovingTabindex(tab, onGlobalSettings) {
  return Object.fromEntries(
    ["sprint-mgmt", "more"].map(
      (t) => {
        const ownsTab =
          !onGlobalSettings &&
          (t === tab ||
            (_GROUP_CHILDREN[t] && _GROUP_CHILDREN[t].includes(tab)));
        return [t, ownsTab ? 0 : -1];
      },
    ),
  );
}

export function switchTab(tab, pushHistory) {
  // Removed tabs (#2025, #2493): the Failures tab is gone; History(failed) replaces it.
  // console.warn makes stale internal callers visible in development (#2063).
  if (tab === "metrics" || tab === "logs" || tab === "status") {
    console.warn(
      '[tabs] switchTab("' +
        tab +
        '"): tab removed in #2025, redirecting to History (failed)',
    );
    tab = "failures";
  }
  if (tab === "failures") {
    tab = "sprint-mgmt";
    setDeepLink("history", "failed");
  }

  if (_activeTab === "sprint-mgmt" && tab !== "sprint-mgmt") {
    if (_smgmtLivePollId !== null) {
      clearInterval(_smgmtLivePollId);
      _smgmtLivePollId = null;
    }
    if (_smgmtLogPollId !== null) {
      clearInterval(_smgmtLogPollId);
      _smgmtLogPollId = null;
    }
  }

  if (_activeTab === "deploy" && tab !== "deploy") {
    deployTabDestroy();
  }

  _activeTab = tab;
  if (typeof globalThis._smgmtSyncRunVisible === "function") globalThis._smgmtSyncRunVisible();

  const onGlobalSettings = tab === "global-settings";
  _globalSettingsLinkActive(onGlobalSettings);
  const projHeader = document.getElementById("proj-header");
  if (projHeader) projHeader.classList.toggle("hidden", onGlobalSettings);
  const subTabsRow = document.querySelector(".sub-tabs-row");
  if (subTabsRow) subTabsRow.classList.toggle("hidden", onGlobalSettings);

  syncTopTabs();
  closeAllStabDropdowns();

  [
    "sprint-mgmt",
    "tickets",
    "deploy",
    "bulk-create",
    "settings",
    "global-settings",
  ].forEach((t) => {
    const pane = document.getElementById("pane-" + t);
    if (pane) pane.classList.toggle("active", t === tab);
  });

  const newUrl = "/project/" + encodeURIComponent(_slug) + "/" + tab;
  syncTopTabs();
  if (pushHistory !== false) {
    window.history.pushState({ slug: _slug, tab }, "", newUrl);
  }

  if (tab === "tickets") {
    loadTickets();
  }

  if (tab === "sprint-mgmt") {
    if (_deepLinkSprintSubView()) _applyDeepLinkSubView();
    else _smgmtShowSubView(_smgmtSavedSubView() || "board");
  }

  if (tab === "sprint-mgmt" && !_sprintMgmtLoaded && _cachedFullRepo[_slug]) {
    _sprintMgmtLoaded = true;
    loadSprintMgmt().then(() => _smgmtArInit());
    _histLoadLedger(_cachedFullRepo[_slug]);
  } else if (tab === "sprint-mgmt" && _sprintMgmtLoaded) {
    if (_arTickerId === null && _arInterval > 0) _smgmtArStartTicker();
  }

  if (tab === "bulk-create") {
    _bcInitTab();
    _lpRenderBc();
  }
  if (tab === "deploy") deployTabInit();
  if (tab === "settings") projSettingsInit();
  if (tab === "global-settings") {
    settingsInitValues();
    settingsPopulateRepos();
    globalSettingsLoad();
  }

  if (typeof window._smgmtUpdateSelectionUI === "function")
    window._smgmtUpdateSelectionUI();
  if (typeof window._bulkUpdateActionBar === "function")
    window._bulkUpdateActionBar();
  if (typeof window._smgmtUpdateToolbarTop === "function")
    window._smgmtUpdateToolbarTop();
}

export function toggleStabDropdown(name, e) {
  e.stopPropagation();
  const group = document.getElementById("stab-group-" + name);
  const isOpen = group.classList.contains("open");
  closeAllStabDropdowns();
  if (!isOpen) {
    group.classList.add("open");
    // At ≤430px, .sub-tabs { overflow-x: auto } forces overflow-y: auto (CSS
    // spec forbids overflow-x:auto + overflow-y:visible), which clips the
    // absolutely-positioned .stab-dropdown even though its containing block
    // (.sub-tabs-row) is above the scroll container. Fix: position the dropdown
    // as fixed using the trigger's viewport rect so it escapes the clip edge.
    if (window.innerWidth <= 430) {
      const trigger = group.querySelector(".stab-trigger");
      const dropdown = group.querySelector(".stab-dropdown");
      if (trigger && dropdown) {
        const rect = trigger.getBoundingClientRect();
        dropdown.style.setProperty("position", "fixed");
        dropdown.style.setProperty("top", rect.bottom + 2 + "px");
        dropdown.style.setProperty("left", rect.left + "px");
      }
    }
  }
}

export function closeAllStabDropdowns() {
  document.querySelectorAll(".stab-group.open").forEach((g) => {
    g.classList.remove("open");
    // Reset any inline position styles set by the mobile fixed-position fix.
    const dropdown = g.querySelector(".stab-dropdown");
    if (dropdown) {
      dropdown.style.removeProperty("position");
      dropdown.style.removeProperty("top");
      dropdown.style.removeProperty("left");
    }
  });
}

document.addEventListener("click", closeAllStabDropdowns);

// More menu keyboard support: Esc closes (focus back to trigger); arrows move between items.
document.addEventListener("keydown", function (e) {
  const group = document.getElementById("stab-group-more");
  if (!group || !group.classList.contains("open")) return;
  const trigger = document.getElementById("stab-more-trigger");
  const items = Array.from(group.querySelectorAll('[role="menuitem"]'));
  if (e.key === "Escape") {
    e.preventDefault();
    closeAllStabDropdowns();
    if (trigger) trigger.focus();
  } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const i = items.indexOf(document.activeElement);
    const n = items.length;
    const next = e.key === "ArrowDown" ? (i + 1) % n : (i - 1 + n) % n;
    if (items[next]) items[next].focus();
  }
});

const _subTabsEl = document.getElementById("sub-tabs");
if (_subTabsEl) {
  _subTabsEl.addEventListener("keydown", function (e) {
    const enabledTabs = [
      "plan",
      "run",
      "history",
      "more",
    ];
    const focused = document.activeElement;
    const currentId = focused ? focused.id.replace("stab-", "").replace("more-trigger", "more") : null;
    const currentIdx = enabledTabs.indexOf(currentId);
    if (currentIdx < 0) return;

    if (e.key === "ArrowRight") {
      e.preventDefault();
      const next = enabledTabs[(currentIdx + 1) % enabledTabs.length];
      document.getElementById(next === "more" ? "stab-more-trigger" : "stab-" + next).focus();
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      const prev =
        enabledTabs[(currentIdx - 1 + enabledTabs.length) % enabledTabs.length];
      document.getElementById(prev === "more" ? "stab-more-trigger" : "stab-" + prev).focus();
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      if (currentId === "more") {
        toggleStabDropdown("more", e);
        const first = document.querySelector("#stab-group-more.open [role=menuitem]");
        if (first) first.focus();
      } else if (currentId) projNavTop(currentId);
    }
  });
}

window.addEventListener("popstate", function (e) {
  const { slug, tab, view, filter } = parseUrl();
  const effSlug = slug || (e.state && e.state.slug);
  const effTab = (slug ? tab : e.state && e.state.tab) || "sprint-mgmt";
  if (!effSlug) return;
  if (effSlug !== _slug) {
    _ticketsRepo = null;
  }
  _slug = effSlug;
  setDeepLink(view || (effTab === "sprint-mgmt" ? "board" : null), filter);
  _evlState.errorsOnly = filter === "errors";
  switchTab(effTab, false);
});
