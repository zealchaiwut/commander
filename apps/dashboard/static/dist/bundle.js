(() => {
  var __defProp = Object.defineProperty;
  var __export = (target, all) => {
    for (var name in all)
      __defProp(target, name, { get: all[name], enumerable: true });
  };

  // apps/dashboard/static/src/logpanel.js
  var AGENT_NAMES = [
    "coder",
    "tester",
    "reviewer",
    "documenter",
    "estimator",
    "BA"
  ];
  function escapeLogHtml(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  var TOKEN_RE = /(#\d+)|\b(coder|tester|reviewer|documenter|estimator|BA)\b/gi;
  function extractRaw(text) {
    const s = String(text == null ? "" : text).trim();
    if (s.length === 0 || s[0] !== "{")
      return s;
    try {
      const obj = JSON.parse(s);
      if (typeof obj.raw === "string")
        return obj.raw;
    } catch (_) {
    }
    return s;
  }
  function colorizeLogLine2(text, repo) {
    const escaped = escapeLogHtml(extractRaw(text));
    return escaped.replace(TOKEN_RE, function(match, issue, agent) {
      if (issue) {
        const num2 = issue.slice(1);
        const href = repo ? "https://github.com/" + repo + "/issues/" + num2 : "#";
        return '<a class="log-chip log-chip--issue" href="' + escapeLogHtml(href) + '" target="_blank" rel="noopener">' + issue + "</a>";
      }
      const key = agent.toLowerCase();
      return '<span class="log-chip log-chip--agent log-agent-' + key + '">' + agent + "</span>";
    });
  }

  // apps/dashboard/static/src/progress-activity.js
  function _e(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function _detectMode(payload) {
    if (payload.mode)
      return payload.mode;
    if (Array.isArray(payload.steps) && payload.steps.length > 0)
      return "stepper";
    if (payload.total != null)
      return "bar";
    return "indeterminate";
  }
  var _STEP_ICON = {
    pending: "\u25CB",
    checking: "\u2026",
    running: "\u25CF",
    done: "\u2713",
    pass: "\u2713",
    fixed: "\u2713",
    failed: "\u2717"
  };
  var _LOG_CLASS = {
    dispatch: "pa-log-dispatch",
    success: "pa-log-success",
    warn: "pa-log-warn",
    fail: "pa-log-fail"
  };
  function _barHtml(p) {
    const done = Number(p.done ?? 0);
    const total = Number(p.total ?? 0);
    const pct = total > 0 ? Math.min(100, Math.round(done / total * 100)) : 0;
    const shimmer = pct < 100 ? '<div class="pa-bar-shimmer"></div>' : "";
    const countsHtml = total > 0 ? `<span class="pa-counts">${done} of ${total}</span>` : "";
    const estHtml = p.est_remaining_minutes != null ? `<span class="pa-est-rem">~${_e(p.est_remaining_minutes)}m remaining</span>` : "";
    return `<div class="pa-bar-track">
    <div class="pa-bar-fill" style="transform:scaleX(${pct / 100})">${shimmer}</div>
  </div>
  <div class="pa-bar-meta">
    <span class="pa-current">${_e(p.current)}</span>
    ${countsHtml}
    ${estHtml}
  </div>`;
  }
  function _stepperHtml(p) {
    const steps = Array.isArray(p.steps) ? p.steps : [];
    const rows = steps.map((s) => {
      const state = _e(s.state || "pending");
      const icon = _STEP_ICON[s.state] || "\u25CB";
      const note = s.note ? `<span class="pa-step-note">${_e(s.note)}</span>` : "";
      return `<div class="pa-step pa-step--${state}" id="pa-step-${_e(s.key || "")}">
      <span class="pa-step-icon" aria-hidden="true">${icon}</span>
      <div class="pa-step-content">
        <span class="pa-step-name">${_e(s.label || s.key || "")}</span>
        ${note}
      </div>
    </div>`;
    }).join("");
    return `<div class="pa-steps">${rows}</div>`;
  }
  function _indeterminateHtml(p) {
    const cur = p.current ? `<span class="pa-current">${_e(p.current)}</span>` : "";
    return `<div class="pa-indeterminate">
    <div class="pa-spinner"></div>
    ${cur}
    <div class="pa-indet-shimmer"></div>
  </div>`;
  }
  function _doneHtml(p) {
    const txt = p.result ? _e(p.result) : "Done";
    return `<div class="pa-done">
    <span class="pa-done-icon" aria-hidden="true">\u2713</span>
    <span class="pa-result">${txt}</span>
  </div>`;
  }
  function _errorHtml(p, opts) {
    const msg = p.error || "An error occurred.";
    const fn = opts.retryFn || "";
    const retryBtn = fn ? `<button class="pa-retry-btn" type="button" onclick="${_e(fn)}()">Retry</button>` : `<button class="pa-retry-btn" type="button">Retry</button>`;
    return `<div class="pa-error">
    <div class="pa-error-msg">${_e(msg)}</div>
    ${retryBtn}
  </div>`;
  }
  function _logLineHtml(line, colorize) {
    if (!line)
      return "";
    if (typeof line === "string") {
      const msg2 = colorize ? colorize(line, "") : _e(line);
      return `<div class="pa-log-line"><span class="pa-log-msg">${msg2}</span></div>`;
    }
    const cls = _LOG_CLASS[line.type] || "";
    const tsHtml = line.timestamp && line.timestamp !== "\u2014" ? `<span class="pa-log-time">${_e(line.timestamp)}</span>` : "";
    const msg = colorize ? colorize(String(line.message || ""), "") : _e(line.message || "");
    return `<div class="pa-log-line${cls ? " " + cls : ""}">${tsHtml}<span class="pa-log-msg">${msg}</span></div>`;
  }
  function _logSectionHtml(p, rootId, opts) {
    const lines = Array.isArray(p.log_tail) ? p.log_tail : [];
    const colorize = opts.colorize || null;
    const collapsed = opts.logCollapsed ? " pa-log-collapsed" : "";
    const streamId = rootId ? ` id="pa-log-stream-${_e(rootId)}"` : "";
    const toggleArg = rootId ? `'${_e(rootId)}'` : "''";
    const agentSlot = opts.logHeaderAgentHtml || "";
    const emptyMsg = '<div class="pa-log-line" style="color:var(--text-sub)">Waiting for log\u2026</div>';
    const linesHtml = lines.length ? lines.map((l) => _logLineHtml(l, colorize)).join("") : emptyMsg;
    return `<div class="pa-log">
    <div class="pa-log-header" onclick="paToggleLog(${toggleArg})" role="button" tabindex="0"
         onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();paToggleLog(${toggleArg})}">
      <span class="pa-log-indicator" aria-hidden="true"></span>
      <span class="pa-log-label">live</span>
      ${agentSlot}
      <button class="pa-log-toggle-btn" type="button" aria-label="Toggle log" tabindex="-1">&#9650;</button>
    </div>
    <div class="pa-log-stream${collapsed}"${streamId}>${linesHtml}</div>
  </div>`;
  }
  function renderProgressActivity2(payload, opts) {
    if (!payload || typeof payload !== "object")
      payload = {};
    opts = opts || {};
    const status = payload.status || "running";
    const mode = _detectMode(payload);
    const rootId = opts.id || "";
    const idAttr = rootId ? ` id="${_e(rootId)}"` : "";
    let bodyHtml;
    if (status === "done") {
      bodyHtml = _doneHtml(payload);
    } else if (status === "error") {
      bodyHtml = _errorHtml(payload, opts);
    } else if (mode === "stepper") {
      bodyHtml = _stepperHtml(payload);
    } else if (mode === "bar") {
      bodyHtml = _barHtml(payload);
    } else {
      bodyHtml = _indeterminateHtml(payload);
    }
    const showLog = !opts.hideLog && status !== "done" && status !== "error" && (status === "running" || Array.isArray(payload.log_tail));
    const logHtml = showLog ? _logSectionHtml(payload, rootId, opts) : "";
    return `<div class="pa-root pa-mode-${_e(mode)} pa-status-${_e(status)}"${idAttr}>${bodyHtml}${logHtml}</div>`;
  }
  function updateProgressActivityLog(rootId, logTail, colorize) {
    if (typeof document === "undefined")
      return;
    const streamEl = document.getElementById("pa-log-stream-" + rootId);
    if (!streamEl)
      return;
    const lines = Array.isArray(logTail) ? logTail : [];
    const emptyMsg = '<div class="pa-log-line" style="color:var(--text-sub)">Waiting for log\u2026</div>';
    streamEl.innerHTML = lines.length ? lines.map((l) => _logLineHtml(l, colorize || null)).join("") : emptyMsg;
    streamEl.scrollTop = streamEl.scrollHeight;
  }
  function patchProgressActivityInPlace2(rootId, payload, opts) {
    if (typeof document === "undefined" || !rootId)
      return false;
    const root2 = document.getElementById(rootId);
    if (!root2)
      return false;
    const status = payload.status || "running";
    if (status === "done" || status === "error")
      return false;
    const mode = payload.mode || _detectMode(payload);
    if (mode !== "bar")
      return false;
    const fill = root2.querySelector(".pa-bar-fill");
    if (!fill)
      return false;
    const done = Number(payload.done ?? 0);
    const total = Number(payload.total ?? 0);
    const pct = total > 0 ? Math.min(100, Math.round(done / total * 100)) : 0;
    fill.style.transform = `scaleX(${pct / 100})`;
    const cur = root2.querySelector(".pa-current");
    if (cur && payload.current != null)
      cur.textContent = String(payload.current);
    const counts = root2.querySelector(".pa-counts");
    if (counts) {
      counts.textContent = total > 0 ? `${done} of ${total}` : "";
    }
    if (Array.isArray(payload.log_tail)) {
      updateProgressActivityLog(rootId, payload.log_tail, opts && opts.colorize);
    }
    return true;
  }
  function paToggleLog(rootId) {
    if (typeof document === "undefined")
      return;
    const el = document.getElementById("pa-log-stream-" + rootId);
    if (el)
      el.classList.toggle("pa-log-collapsed");
  }
  var PA_CSS = `
@keyframes pa-shimmer {
  0%   { left: -40%; }
  100% { left: 110%; }
}
@keyframes pa-spin {
  to { transform: rotate(360deg); }
}
@keyframes pa-pulse {
  0%, 100% { opacity: 1; }
  50%       { opacity: .4; }
}

.pa-root {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif;
}

/* \u2500\u2500 Bar mode \u2500\u2500 */
.pa-bar-track {
  height: 4px;
  background: var(--green-bg);
  border-radius: 2px;
  overflow: hidden;
  position: relative;
  margin: 0 16px;
}
.pa-bar-fill {
  height: 100%;
  width: 100%;
  background: var(--green);
  border-radius: 2px;
  transform-origin: left;
  transition: transform .6s ease;
  position: relative;
  overflow: hidden;
}
.pa-bar-shimmer {
  position: absolute;
  top: 0; left: -40%;
  width: 40%; height: 100%;
  background: linear-gradient(90deg, transparent 0%, rgba(255,255,255,.1) 50%, transparent 100%);
  animation: pa-shimmer 1.8s ease-in-out infinite;
}
.pa-bar-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 16px 0;
  font-size: 12px;
  color: var(--text-muted);
  min-height: 22px;
}
.pa-current {
  flex: 1;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.pa-counts {
  font-family: 'SF Mono', ui-monospace, 'Cascadia Code', monospace;
  font-weight: 600;
  color: var(--text);
  flex-shrink: 0;
}
.pa-est-rem {
  color: var(--text-sub);
  font-size: 12px;
  flex-shrink: 0;
}

/* \u2500\u2500 Stepper mode \u2500\u2500 */
.pa-steps {
  display: flex;
  flex-direction: column;
  padding: 8px 16px;
}
.pa-step {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 4px 0;
  min-height: 28px;
}
.pa-step-icon {
  width: 16px;
  height: 16px;
  flex-shrink: 0;
  margin-top: 1px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
}
.pa-step--pending  .pa-step-icon { color: var(--text-sub); }
.pa-step--checking .pa-step-icon { color: var(--blue); }
.pa-step--running  .pa-step-icon { color: var(--blue); }
.pa-step--done     .pa-step-icon { color: var(--green); }
.pa-step--pass     .pa-step-icon { color: var(--green); }
.pa-step--fixed    .pa-step-icon { color: var(--amber); }
.pa-step--failed   .pa-step-icon { color: var(--red); }
.pa-step-content {
  display: flex;
  flex-direction: column;
  gap: 1px;
}
.pa-step-name {
  font-size: 13px;
  color: var(--text);
}
.pa-step-note {
  font-size: 12px;
  color: var(--text-sub);
}

/* \u2500\u2500 Indeterminate mode \u2500\u2500 */
.pa-indeterminate {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
}
.pa-spinner {
  width: 14px;
  height: 14px;
  flex-shrink: 0;
  border: 2px solid var(--green-bg);
  border-top-color: var(--green);
  border-radius: 50%;
  animation: pa-spin .8s linear infinite;
}
.pa-indet-shimmer {
  height: 4px;
  flex: 1;
  background: var(--green-bg);
  border-radius: 2px;
  position: relative;
  overflow: hidden;
}
.pa-indet-shimmer::after {
  content: '';
  position: absolute;
  top: 0; left: -40%;
  width: 40%; height: 100%;
  background: linear-gradient(90deg, transparent 0%, var(--green-bg) 50%, transparent 100%);
  animation: pa-shimmer 1.8s ease-in-out infinite;
}

/* \u2500\u2500 Done end state \u2500\u2500 */
.pa-done {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
}
.pa-done-icon {
  color: var(--green);
  font-size: 14px;
  flex-shrink: 0;
}
.pa-result {
  font-size: 13px;
  color: var(--text-muted);
}

/* \u2500\u2500 Error end state \u2500\u2500 */
.pa-error {
  padding: 8px 16px;
}
.pa-error-msg {
  font-size: 13px;
  color: var(--red);
  margin-bottom: 8px;
}
.pa-retry-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 12px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  color: var(--red);
  border: 1px solid var(--red);
  background: var(--surface);
  transition: background .12s;
  font-family: inherit;
}
.pa-retry-btn:hover { background: var(--red-bg); }

/* \u2500\u2500 Live-log slot \u2500\u2500 */
.pa-log {
  border-top: 1px solid var(--border);
  background: var(--bg);
}
.pa-log-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  font-family: 'SF Mono', ui-monospace, 'Cascadia Code', monospace;
  font-size: 12px;
  color: var(--text-muted);
  cursor: pointer;
  user-select: none;
}
.pa-log-header:focus-visible {
  outline: 2px solid var(--blue);
  outline-offset: -2px;
}
.pa-log-indicator {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--green);
  flex-shrink: 0;
  animation: pa-pulse 2s ease-in-out infinite;
}
.pa-log-label { flex: 1; }
.pa-log-toggle-btn {
  background: none;
  border: none;
  padding: 0 2px;
  font-size: 12px;
  color: var(--text-sub);
  cursor: pointer;
  font-family: inherit;
}
.pa-log-stream {
  max-height: 200px;
  overflow-y: auto;
  font-family: 'SF Mono', ui-monospace, 'Cascadia Code', monospace;
  font-size: 12px;
  line-height: 1.7;
  padding: 0 16px 8px;
}
.pa-log-stream.pa-log-collapsed { display: none; }
.pa-log-line {
  display: flex;
  gap: 8px;
}
.pa-log-time {
  color: var(--text-sub);
  flex-shrink: 0;
}
.pa-log-msg {
  color: var(--text);
  flex: 1;
  word-break: break-all;
}
.pa-log-line.pa-log-dispatch .pa-log-msg { color: var(--blue); }
.pa-log-line.pa-log-success  .pa-log-msg { color: var(--green); }
.pa-log-line.pa-log-warn     .pa-log-msg { color: var(--amber); }
.pa-log-line.pa-log-fail     .pa-log-msg { color: var(--red); }
`;
  var _cssInjected = false;
  function injectProgressActivityCss() {
    if (_cssInjected || typeof document === "undefined")
      return;
    _cssInjected = true;
    const style = document.createElement("style");
    style.dataset.paStyle = "1";
    style.textContent = PA_CSS;
    document.head.appendChild(style);
  }

  // apps/dashboard/static/src/progress-host.js
  var BOARD_OVERLAY_PA_ID = "board-overlay-pa";
  var _payloadById = /* @__PURE__ */ new Map();
  var _MAX_LOG_LINES = 200;
  function _resolveHost(host) {
    if (!host)
      return null;
    if (typeof host === "string") {
      if (typeof document === "undefined")
        return null;
      return document.getElementById(host);
    }
    return host;
  }
  function _resolvePaId(hostEl, explicitId) {
    if (explicitId)
      return explicitId;
    if (hostEl && hostEl.dataset && hostEl.dataset.paId)
      return hostEl.dataset.paId;
    const hostId = hostEl && hostEl.id ? hostEl.id : "progress-activity-host";
    return `${hostId}-pa`;
  }
  function _snapshot(payload) {
    return JSON.parse(JSON.stringify(payload || {}));
  }
  function _storePayload(paId, payload) {
    const snap = _snapshot(payload);
    _payloadById.set(paId, snap);
    return snap;
  }
  function _logStreamId(paId) {
    return `pa-log-stream-${paId}`;
  }
  function _captureLogScroll(paId) {
    if (typeof document === "undefined")
      return null;
    const el = document.getElementById(_logStreamId(paId));
    if (!el)
      return null;
    return {
      top: el.scrollTop,
      atBottom: el.scrollHeight - el.scrollTop - el.clientHeight < 8
    };
  }
  function _restoreLogScroll(paId, state) {
    if (!state || typeof document === "undefined")
      return;
    const el = document.getElementById(_logStreamId(paId));
    if (!el)
      return;
    if (state.atBottom)
      el.scrollTop = el.scrollHeight;
    else
      el.scrollTop = state.top;
  }
  function _renderIntoHost(hostEl, payload, opts) {
    if (!hostEl)
      return;
    const renderOpts = opts || {};
    const paId = _resolvePaId(hostEl, renderOpts.id);
    const scrollState = _captureLogScroll(paId);
    hostEl.innerHTML = renderProgressActivity2(payload, renderOpts);
    _restoreLogScroll(paId, scrollState);
  }
  function mountProgressActivity2(host, payload, opts) {
    const hostEl = _resolveHost(host);
    if (!hostEl)
      return null;
    const paId = _resolvePaId(hostEl, opts && opts.id);
    const renderOpts = Object.assign({}, opts || {}, { id: paId });
    const next = _storePayload(paId, payload || {});
    if (hostEl.dataset)
      hostEl.dataset.paId = paId;
    hostEl.hidden = false;
    _renderIntoHost(hostEl, next, renderOpts);
    return next;
  }
  function getProgressActivityPayload(host) {
    const hostEl = _resolveHost(host);
    const paId = hostEl ? _resolvePaId(hostEl) : typeof host === "string" ? host : null;
    if (!paId)
      return null;
    const payload = _payloadById.get(paId);
    return payload ? _snapshot(payload) : null;
  }
  function patchProgressActivity(host, patch, opts) {
    const hostEl = _resolveHost(host);
    if (!hostEl)
      return null;
    const paId = _resolvePaId(hostEl, opts && opts.id);
    const prev = _payloadById.get(paId) || {};
    const next = Object.assign({}, prev, patch || {});
    if (hostEl.dataset)
      hostEl.dataset.paId = paId;
    _storePayload(paId, next);
    _renderIntoHost(hostEl, next, Object.assign({}, opts || {}, { id: paId }));
    return _snapshot(next);
  }
  function patchProgressActivityStep(host, stepKey, state, note, opts) {
    const hostEl = _resolveHost(host);
    if (!hostEl)
      return null;
    const paId = _resolvePaId(hostEl, opts && opts.id);
    const prev = _payloadById.get(paId) || {};
    const steps = Array.isArray(prev.steps) ? prev.steps.slice() : [];
    const idx = steps.findIndex((s) => s && s.key === stepKey);
    const normState = state === "fail" ? "failed" : state;
    if (idx >= 0) {
      steps[idx] = Object.assign({}, steps[idx], { state: normState, note: note || "" });
    } else {
      steps.push({ key: stepKey, label: stepKey, state: normState, note: note || "" });
    }
    return patchProgressActivity(
      hostEl,
      { steps, mode: prev.mode || "stepper" },
      Object.assign({}, opts || {}, { id: paId })
    );
  }
  function appendProgressActivityLog2(host, line, type, opts) {
    const hostEl = _resolveHost(host);
    if (!hostEl)
      return null;
    const paId = _resolvePaId(hostEl, opts && opts.id);
    const prev = _payloadById.get(paId) || {};
    const nextTail = Array.isArray(prev.log_tail) ? prev.log_tail.slice() : [];
    if (line != null && line !== "") {
      if (typeof line === "string") {
        nextTail.push({
          type: type || "dispatch",
          message: line,
          timestamp: (/* @__PURE__ */ new Date()).toLocaleTimeString()
        });
      } else {
        nextTail.push(line);
      }
    }
    const logTail = nextTail.slice(-_MAX_LOG_LINES);
    return patchProgressActivity(
      hostEl,
      { log_tail: logTail },
      Object.assign({}, opts || {}, { id: paId })
    );
  }
  function unmountProgressActivity2(host) {
    const hostEl = _resolveHost(host);
    if (!hostEl)
      return;
    const paId = _resolvePaId(hostEl);
    hostEl.innerHTML = "";
    hostEl.hidden = true;
    if (hostEl.dataset)
      delete hostEl.dataset.paId;
    _payloadById.delete(paId);
  }

  // apps/dashboard/static/src/shell/nav.js
  var nav_exports = {};
  __export(nav_exports, {
    MORE_TABS: () => MORE_TABS,
    TOP_TABS: () => TOP_TABS,
    applyEnvChip: () => applyEnvChip,
    applyFailedBadge: () => applyFailedBadge,
    envChipState: () => envChipState,
    failedBadgeState: () => failedBadgeState,
    failedTicketCount: () => failedTicketCount,
    histFilterChange: () => histFilterChange,
    isFailedFilterOn: () => isFailedFilterOn,
    liveState: () => liveState,
    projNavTop: () => projNavTop,
    refreshFailedBadge: () => refreshFailedBadge,
    resolveLegacyRoute: () => resolveLegacyRoute,
    setDeepLink: () => setDeepLink,
    setLiveState: () => setLiveState,
    sprintsNeedingActionCount: () => sprintsNeedingActionCount,
    syncTopTabs: () => syncTopTabs,
    topTabFor: () => topTabFor
  });
  var MORE_TABS = ["tickets", "deploy", "settings"];
  var SUBVIEW_TO_TOP = { board: "plan", running: "run", history: "history" };
  var TOP_TO_SUBVIEW = { plan: "board", run: "running", history: "history" };
  var TOP_TABS = ["plan", "run", "history", "more"];
  function topTabFor(tab, subView) {
    if (tab === "global-settings")
      return null;
    if (tab === "sprint-mgmt")
      return SUBVIEW_TO_TOP[subView || "board"] || "plan";
    if (tab === "bulk-create")
      return null;
    if (MORE_TABS.includes(tab))
      return "more";
    return "plan";
  }
  function resolveLegacyRoute(state, hash) {
    const h = String(hash || "").replace(/^#\/?/, "").toLowerCase();
    if (state && state.tab === "failures" || h === "failures") {
      return { ...state, tab: "sprint-mgmt", view: "history", filter: "failed" };
    }
    return state;
  }
  function failedTicketCount(rows) {
    if (!Array.isArray(rows))
      return 0;
    const ids = /* @__PURE__ */ new Set();
    let unnumbered = 0;
    rows.forEach((r) => {
      if (r && r.issue_number)
        ids.add(String(r.issue_number));
      else
        unnumbered += 1;
    });
    return ids.size + unnumbered;
  }
  function sprintsNeedingActionCount(counts) {
    const c = counts || {};
    return ["failed", "partial", "ready", "signoff"].reduce((n, k) => n + (Number(c[k]) > 0 ? Number(c[k]) : 0), 0);
  }
  function failedBadgeState(count) {
    const n = Number(count) > 0 ? Number(count) : 0;
    return { text: n > 0 ? String(n) : "", hidden: n === 0 };
  }
  function liveState(connected) {
    if (connected === null || connected === void 0)
      return "pending";
    return connected ? "live" : "offline";
  }
  function envChipState(info) {
    if (!info)
      return null;
    const env = String(info.env || info.environment || "").toLowerCase();
    const parts = [];
    if (env)
      parts.push(env.toUpperCase());
    if (info.port)
      parts.push(":" + info.port);
    const sha = String(info.sha || "").slice(0, 8);
    const branch = info.branch && info.branch !== "unknown" ? info.branch : "";
    if (sha && sha !== "unknown")
      parts.push((branch ? branch + " " : "") + sha);
    return { text: parts.join(" \xB7 "), env, banner: env !== "" && env !== "prd" };
  }
  function applyEnvChip(info) {
    const st = envChipState(info);
    const chip2 = document.getElementById("env-chip");
    const banner = document.getElementById("env-banner");
    if (!st || !st.text)
      return;
    if (chip2) {
      chip2.textContent = st.text;
      chip2.setAttribute("data-env", st.env);
      chip2.hidden = false;
    }
    if (banner) {
      banner.setAttribute("data-env", st.env);
      banner.hidden = !st.banner;
    }
  }
  function syncTopTabs() {
    const top = topTabFor(_activeTab, typeof _smgmtSubView === "string" ? _smgmtSubView : "board");
    TOP_TABS.forEach((t) => {
      const btn = document.getElementById(t === "more" ? "stab-more-trigger" : "stab-" + t);
      if (!btn)
        return;
      const on = t === top;
      btn.classList.toggle("active", on);
      btn.setAttribute("aria-selected", String(on));
      btn.tabIndex = on || top === null && t === "plan" ? 0 : -1;
    });
    document.querySelectorAll("#stab-group-more .stab-dropdown .stab").forEach((b) => {
      const on = b.id === "stab-" + _activeTab;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", String(on));
    });
  }
  function setDeepLink(view, filter) {
    try {
      _deepLinkView = view;
      _deepLinkFilter = filter;
    } catch (_) {
    }
  }
  function projNavTop(name) {
    const sub = TOP_TO_SUBVIEW[name];
    if (!sub)
      return;
    setDeepLink(null, null);
    const qs = "?view=" + sub;
    window.history.pushState(
      { slug: _slug, tab: "sprint-mgmt" },
      "",
      "/project/" + encodeURIComponent(_slug) + "/sprint-mgmt" + qs
    );
    switchTab("sprint-mgmt", false);
    _smgmtShowSubView(sub);
    syncTopTabs();
  }
  function setLiveState(connected) {
    const el = document.getElementById("proj-live");
    if (!el)
      return;
    const st = liveState(connected);
    el.setAttribute("data-state", st);
    el.classList.toggle("is-live", st === "live");
    const t = el.querySelector(".proj-live-text");
    if (t)
      t.textContent = st === "live" ? "Live" : st === "offline" ? "Paused" : "";
    el.hidden = st === "pending";
    const skel = document.getElementById("proj-live-skel");
    if (skel)
      skel.hidden = st !== "pending";
    const hint = document.getElementById("shell-stale-hint");
    if (hint && st !== "offline")
      hint.hidden = true;
    else if (hint && hint.textContent)
      hint.hidden = false;
  }
  if (typeof document !== "undefined" && document.addEventListener) {
    document.addEventListener("commander:env", (e) => applyEnvChip(e.detail));
    if (globalThis.commanderEnvInfo)
      applyEnvChip(globalThis.commanderEnvInfo);
  }
  var _failedFilterOn = false;
  function isFailedFilterOn() {
    return _failedFilterOn;
  }
  function histFilterChange(value) {
    _failedFilterOn = value === "failed";
    const sel = document.getElementById("hist-filter-select");
    if (sel)
      sel.value = _failedFilterOn ? "failed" : "";
    const wrap = document.getElementById("hist-failed-wrap");
    if (wrap)
      wrap.hidden = !_failedFilterOn;
    const ledger = document.getElementById("hist-ledger");
    if (ledger)
      ledger.hidden = _failedFilterOn;
    if (_failedFilterOn && typeof globalThis.failuresInit === "function")
      globalThis.failuresInit();
  }
  function applyFailedBadge(count) {
    const b = document.getElementById("nav-failed-badge");
    if (!b)
      return;
    const s = failedBadgeState(count);
    b.textContent = s.text;
    b.hidden = s.hidden;
  }
  async function refreshFailedBadge() {
    const repo = typeof _projectData !== "undefined" && _projectData && _projectData.repo || _cachedFullRepo && _cachedFullRepo[_slug];
    if (!repo)
      return;
    try {
      const resp = await fetch("/api/sprints/history/counts?project=" + encodeURIComponent(repo));
      if (!resp.ok)
        return;
      applyFailedBadge(sprintsNeedingActionCount(await resp.json()));
    } catch (_) {
    }
  }
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape")
      return;
    if (typeof globalThis.closeCreateMenu === "function")
      globalThis.closeCreateMenu();
    document.querySelectorAll(".stab-group.open").forEach((g) => {
      g.classList.remove("open");
      const t = g.querySelector(".stab-trigger");
      if (t) {
        t.setAttribute("aria-expanded", "false");
        t.focus();
      }
    });
  });

  // apps/dashboard/static/src/shell/tabs.js
  function switchTab2(tab, pushHistory) {
    if (tab === "metrics" || tab === "logs" || tab === "status") {
      console.warn(
        '[tabs] switchTab("' + tab + '"): tab removed in #2025, redirecting to History (failed)'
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
    const onGlobalSettings = tab === "global-settings";
    _globalSettingsLinkActive(onGlobalSettings);
    const projHeader = document.getElementById("proj-header");
    if (projHeader)
      projHeader.classList.toggle("hidden", onGlobalSettings);
    const subTabsRow = document.querySelector(".sub-tabs-row");
    if (subTabsRow)
      subTabsRow.classList.toggle("hidden", onGlobalSettings);
    syncTopTabs();
    closeAllStabDropdowns();
    [
      "sprint-mgmt",
      "tickets",
      "deploy",
      "bulk-create",
      "settings",
      "global-settings"
    ].forEach((t) => {
      const pane = document.getElementById("pane-" + t);
      if (pane)
        pane.classList.toggle("active", t === tab);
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
      if (_deepLinkSprintSubView())
        _applyDeepLinkSubView();
      else
        _smgmtShowSubView(_smgmtSavedSubView() || "board");
    }
    if (tab === "sprint-mgmt" && !_sprintMgmtLoaded && _cachedFullRepo[_slug]) {
      _sprintMgmtLoaded = true;
      loadSprintMgmt().then(() => _smgmtArInit());
      _histLoadLedger(_cachedFullRepo[_slug]);
    } else if (tab === "sprint-mgmt" && _sprintMgmtLoaded) {
      if (_arTickerId === null && _arInterval > 0)
        _smgmtArStartTicker();
    }
    if (tab === "bulk-create") {
      _bcInitTab();
      _lpRenderBc();
    }
    if (tab === "deploy")
      deployTabInit();
    if (tab === "settings")
      projSettingsInit();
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
  function toggleStabDropdown(name, e) {
    e.stopPropagation();
    const group = document.getElementById("stab-group-" + name);
    const isOpen = group.classList.contains("open");
    closeAllStabDropdowns();
    if (!isOpen) {
      group.classList.add("open");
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
  function closeAllStabDropdowns() {
    document.querySelectorAll(".stab-group.open").forEach((g) => {
      g.classList.remove("open");
      const dropdown = g.querySelector(".stab-dropdown");
      if (dropdown) {
        dropdown.style.removeProperty("position");
        dropdown.style.removeProperty("top");
        dropdown.style.removeProperty("left");
      }
    });
  }
  document.addEventListener("click", closeAllStabDropdowns);
  document.addEventListener("keydown", function(e) {
    const group = document.getElementById("stab-group-more");
    if (!group || !group.classList.contains("open"))
      return;
    const trigger = document.getElementById("stab-more-trigger");
    const items = Array.from(group.querySelectorAll('[role="menuitem"]'));
    if (e.key === "Escape") {
      e.preventDefault();
      closeAllStabDropdowns();
      if (trigger)
        trigger.focus();
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const i = items.indexOf(document.activeElement);
      const n = items.length;
      const next = e.key === "ArrowDown" ? (i + 1) % n : (i - 1 + n) % n;
      if (items[next])
        items[next].focus();
    }
  });
  var _subTabsEl = document.getElementById("sub-tabs");
  if (_subTabsEl) {
    _subTabsEl.addEventListener("keydown", function(e) {
      const enabledTabs = [
        "plan",
        "run",
        "history",
        "more"
      ];
      const focused = document.activeElement;
      const currentId = focused ? focused.id.replace("stab-", "").replace("more-trigger", "more") : null;
      const currentIdx = enabledTabs.indexOf(currentId);
      if (currentIdx < 0)
        return;
      if (e.key === "ArrowRight") {
        e.preventDefault();
        const next = enabledTabs[(currentIdx + 1) % enabledTabs.length];
        document.getElementById(next === "more" ? "stab-more-trigger" : "stab-" + next).focus();
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        const prev = enabledTabs[(currentIdx - 1 + enabledTabs.length) % enabledTabs.length];
        document.getElementById(prev === "more" ? "stab-more-trigger" : "stab-" + prev).focus();
      } else if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        if (currentId === "more") {
          toggleStabDropdown("more", e);
          const first = document.querySelector("#stab-group-more.open [role=menuitem]");
          if (first)
            first.focus();
        } else if (currentId)
          projNavTop(currentId);
      }
    });
  }
  window.addEventListener("popstate", function(e) {
    const { slug: slug2, tab, view, filter } = parseUrl();
    const effSlug = slug2 || e.state && e.state.slug;
    const effTab = (slug2 ? tab : e.state && e.state.tab) || "sprint-mgmt";
    if (!effSlug)
      return;
    if (effSlug !== _slug) {
      _ticketsRepo = null;
    }
    _slug = effSlug;
    setDeepLink(view || (effTab === "sprint-mgmt" ? "board" : null), filter);
    _evlState.errorsOnly = filter === "errors";
    switchTab2(effTab, false);
  });

  // apps/dashboard/static/src/shell/features.js
  var _features = null;
  var _loadFailed = false;
  var FEATURES_NOTICE_ID = "features-unavailable-notice";
  function commanderFeatures() {
    return _features || {};
  }
  function signoffEnabled() {
    return commanderFeatures().signoff === true;
  }
  async function loadCommanderFeatures() {
    try {
      const res = await fetch("/api/environment", { cache: "no-store" });
      if (!res.ok)
        throw new Error(String(res.status));
      const data = await res.json();
      _features = data.features || {};
      _loadFailed = false;
    } catch {
      _features = { signoff: false, planning: false };
      _loadFailed = true;
    }
    const root2 = typeof window !== "undefined" ? window : globalThis;
    root2._commanderFeatures = _features;
    applyFeatureFlags();
    applyFeaturesNotice();
    return _features;
  }
  function _hide(el) {
    if (!el)
      return;
    el.classList.add("hidden");
    el.setAttribute("aria-hidden", "true");
  }
  function applyFeatureFlags() {
    if (!signoffEnabled()) {
      _hide(document.getElementById("snav-signoff"));
    }
  }
  function applyFeaturesNotice() {
    const existing = document.getElementById(FEATURES_NOTICE_ID);
    if (!_loadFailed) {
      if (existing && existing.remove)
        existing.remove();
      return;
    }
    if (existing)
      return;
    const el = document.createElement("div");
    el.id = FEATURES_NOTICE_ID;
    el.setAttribute("role", "alert");
    el.style.cssText = "padding:6px 12px;font-size:12px;background:#fef3c7;color:#92400e;border-bottom:1px solid #f59e0b";
    el.textContent = "Features unavailable: could not load /api/environment, so sign-off and planning controls are disabled. Reload to retry.";
    const body = document.body;
    if (body && body.insertBefore)
      body.insertBefore(el, body.firstChild);
  }

  // apps/dashboard/static/src/shell/url-parser.js
  var _PATH_RE = /^\/project\/([^/]+)\/?([^/]*)?$/;
  function _parseUrlImpl(pathname, search = "") {
    const m = pathname.match(_PATH_RE);
    const _q = new URLSearchParams(search);
    let view = (_q.get("view") || "").toLowerCase() || null;
    if (view === "run")
      view = "running";
    else if (view === "plan")
      view = "board";
    const filter = (_q.get("filter") || "").toLowerCase() || null;
    if (!m)
      return { slug: null, tab: "sprint-mgmt", view, filter };
    const slug2 = decodeURIComponent(m[1]);
    const rawTab = m[2] || "";
    const tab = rawTab === "tickets" ? "tickets" : rawTab === "sprint" ? "sprint-mgmt" : rawTab === "bulk-create" ? "bulk-create" : rawTab === "failures" ? "sprint-mgmt" : rawTab === "deploy" ? "deploy" : rawTab === "settings" ? "settings" : rawTab === "global-settings" ? "global-settings" : "sprint-mgmt";
    if (rawTab === "failures") {
      return { slug: slug2, tab, view: "history", filter: "failed" };
    }
    return { slug: slug2, tab, view, filter };
  }
  function parseUrl2() {
    const loc = window.location;
    const st = _parseUrlImpl(loc.pathname, loc.search);
    if (/^#\/?failures$/i.test(loc.hash || "")) {
      return { ...st, tab: "sprint-mgmt", view: "history", filter: "failed" };
    }
    return st;
  }

  // apps/dashboard/static/src/shell/router.js
  var _VIEW_TO_SUBVIEW = {
    plan: "board",
    board: "board",
    run: "running",
    running: "running",
    history: "history",
    summary: "history"
  };
  function firstSubView(searchOrView) {
    let v = String(searchOrView || "");
    if (v.charAt(0) === "?" || v.indexOf("=") >= 0) {
      v = new URLSearchParams(v).get("view") || "";
    }
    return _VIEW_TO_SUBVIEW[v.toLowerCase()] || null;
  }
  function renderFirstView(search, show, fallback = "board") {
    const sub = firstSubView(search) || fallback;
    if (sub)
      show(sub);
    return sub;
  }

  // apps/dashboard/static/src/shell/project-switcher.js
  function buildProjectSwitcherOptions(projects, currentSlug) {
    if (!projects || !projects.length)
      return "";
    return projects.map((proj) => {
      const slug2 = proj.slug || "";
      const name = proj.name || slug2;
      const selected = slug2 === currentSlug ? " selected" : "";
      return `<option value="${escHtml(slug2)}"${selected}>${escHtml(name)}</option>`;
    }).join("");
  }
  function navigateToProject(slug2, currentSlug, currentTab) {
    if (!slug2 || slug2 === currentSlug)
      return;
    const tab = currentTab || "sprint-mgmt";
    window.location.href = "/project/" + encodeURIComponent(slug2) + "/" + tab;
  }

  // apps/dashboard/static/src/shell/visibility.js
  var _viHandles = /* @__PURE__ */ new Map();
  var _viIdSeq = 1e6;
  function visibilityInterval(fn, delay) {
    const fakeId = ++_viIdSeq;
    let realId = null;
    function stop() {
      if (realId === null)
        return;
      clearInterval(realId);
      realId = null;
    }
    function onVisChange() {
      if (typeof document === "undefined")
        return;
      if (document.hidden) {
        stop();
      } else {
        stop();
        fn();
        realId = setInterval(fn, delay);
      }
    }
    if (typeof document !== "undefined") {
      document.addEventListener("visibilitychange", onVisChange);
      if (!document.hidden) {
        realId = setInterval(fn, delay);
      }
    }
    _viHandles.set(fakeId, { stop, onVisChange });
    return fakeId;
  }
  function installVisibilityGuard() {
    if (typeof window === "undefined")
      return;
    const _orig = window.clearInterval.bind(window);
    window.clearInterval = (id) => {
      if (_viHandles.has(id)) {
        const { stop, onVisChange } = _viHandles.get(id);
        stop();
        if (typeof document !== "undefined") {
          document.removeEventListener("visibilitychange", onVisChange);
        }
        _viHandles.delete(id);
      } else {
        _orig(id);
      }
    };
  }

  // apps/dashboard/static/src/shell/snav-cache.js
  var _snavNavStatusCache = {};
  var _SNAV_NAV_STATUS_TTL = 15e3;
  async function snavNavStatusFetch(url) {
    const cached = _snavNavStatusCache[url];
    if (cached && Date.now() - cached.ts < _SNAV_NAV_STATUS_TTL) {
      return cached.data;
    }
    const res = await fetch(url);
    if (!res.ok)
      throw new Error("HTTP " + res.status);
    const data = await res.json();
    _snavNavStatusCache[url] = { data, ts: Date.now() };
    return data;
  }
  function snavNavStatusCacheClear(url) {
    if (url) {
      delete _snavNavStatusCache[url];
    } else {
      for (const k of Object.keys(_snavNavStatusCache)) {
        delete _snavNavStatusCache[k];
      }
    }
  }

  // apps/dashboard/static/src/api.js
  var _envPromise = null;
  var _versionPromise = null;
  var _settingsPromise = null;
  function getEnvironment() {
    if (!_envPromise) {
      _envPromise = fetch("/api/environment").then((r) => r.json()).catch((err) => {
        _envPromise = null;
        throw err;
      });
    }
    return _envPromise;
  }
  function getVersion() {
    if (!_versionPromise) {
      _versionPromise = fetch("/api/version", { cache: "no-store" }).then((r) => {
        if (!r.ok)
          throw new Error(`HTTP ${r.status}`);
        return r.json();
      }).catch((err) => {
        _versionPromise = null;
        throw err;
      });
    }
    return _versionPromise;
  }
  function getSettings() {
    if (!_settingsPromise) {
      _settingsPromise = fetch("/api/settings").then((r) => {
        if (!r.ok)
          throw new Error(`HTTP ${r.status}`);
        return r.json();
      }).catch((err) => {
        _settingsPromise = null;
        throw err;
      });
    }
    return _settingsPromise;
  }
  function invalidateSettings() {
    _settingsPromise = null;
  }

  // apps/dashboard/static/src/device-login.js
  var GH_AUTH_POLL_INTERVAL_MS = 2e3;
  var _timer = null;
  function startGhAuthPoll(pollFn) {
    if (_timer != null) {
      clearInterval(_timer);
      _timer = null;
    }
    pollFn();
    _timer = setInterval(pollFn, GH_AUTH_POLL_INTERVAL_MS);
  }
  function stopGhAuthPoll() {
    if (_timer != null) {
      clearInterval(_timer);
      _timer = null;
    }
  }

  // apps/dashboard/static/src/settings/cleanup.js
  var CLN_PA_ID = "ps-cln-pa";
  var _psCleanupConfirmFn = null;
  var _psCleanupBusy = false;
  function _psProjectSlug() {
    const slug2 = typeof _slug !== "undefined" && _slug || window._currentProjectSlug || "";
    return String(slug2 || "").trim();
  }
  function _psProjectRepo() {
    const slug2 = _psProjectSlug();
    if (typeof _cachedFullRepo !== "undefined" && slug2 && _cachedFullRepo[slug2]) {
      return _cachedFullRepo[slug2];
    }
    return slug2;
  }
  function _psCleanupStatus(text) {
    const el = document.getElementById("ps-cleanup-status");
    if (el)
      el.textContent = text || "";
  }
  function _psCleanupLog(tag, message, kind, data) {
    const wrap = document.getElementById("ps-cleanup-log");
    const body = document.getElementById("ps-cleanup-log-body");
    if (!body)
      return;
    if (wrap)
      wrap.hidden = false;
    const ts = (/* @__PURE__ */ new Date()).toLocaleTimeString();
    const kindClass = kind === "ok" ? "ps-cleanup-log-line--ok" : kind === "err" ? "ps-cleanup-log-line--err" : "ps-cleanup-log-line--step";
    let extra = "";
    if (data !== void 0) {
      try {
        extra = " " + JSON.stringify(data);
      } catch (_) {
        extra = " " + String(data);
      }
    }
    const line = document.createElement("div");
    line.className = "ps-cleanup-log-line " + kindClass;
    line.textContent = ts + " [" + tag + "] " + message + extra;
    body.appendChild(line);
    body.scrollTop = body.scrollHeight;
  }
  function psCleanupLogClear() {
    const body = document.getElementById("ps-cleanup-log-body");
    if (body)
      body.innerHTML = "";
    const wrap = document.getElementById("ps-cleanup-log");
    if (wrap)
      wrap.hidden = true;
  }
  function _psCleanupModalReset() {
    _psCleanupConfirmFn = null;
    _psCleanupBusy = false;
    const err = document.getElementById("ps-cln-error");
    if (err) {
      err.textContent = "";
      err.classList.add("hidden");
    }
    const list = document.getElementById("ps-cln-list");
    if (list)
      list.innerHTML = "";
    const summary = document.getElementById("ps-cln-summary");
    if (summary)
      summary.textContent = "";
    const review = document.getElementById("ps-cln-review");
    const progress = document.getElementById("ps-cln-progress");
    if (review)
      review.hidden = false;
    if (progress) {
      progress.hidden = true;
      progress.innerHTML = "";
      unmountProgressActivity("ps-cln-pa-host");
    }
    const confirmBtn = document.getElementById("ps-cln-confirm");
    const doneBtn = document.getElementById("ps-cln-done");
    const cancelBtn = document.getElementById("ps-cln-cancel");
    if (confirmBtn) {
      confirmBtn.hidden = false;
      confirmBtn.disabled = false;
    }
    if (doneBtn)
      doneBtn.hidden = true;
    if (cancelBtn)
      cancelBtn.hidden = false;
  }
  function _psCleanupModalClose() {
    if (_psCleanupBusy)
      return;
    document.getElementById("ps-cln-backdrop")?.classList.add("hidden");
    document.getElementById("ps-cln-modal")?.classList.add("hidden");
    if (typeof _clearBodyInert === "function")
      _clearBodyInert();
    _psCleanupModalReset();
  }
  function _psCleanupModalOpen(title) {
    _psCleanupModalReset();
    const titleEl = document.getElementById("ps-cln-title");
    if (titleEl)
      titleEl.textContent = title || "Cleanup";
    document.getElementById("ps-cln-backdrop")?.classList.remove("hidden");
    document.getElementById("ps-cln-modal")?.classList.remove("hidden");
    if (typeof _setBodyInert === "function") {
      _setBodyInert(["ps-cln-backdrop", "ps-cln-modal"]);
    }
  }
  function _psCleanupModalLoading(message) {
    const progress = document.getElementById("ps-cln-progress");
    const review = document.getElementById("ps-cln-review");
    if (review)
      review.hidden = true;
    if (!progress)
      return;
    progress.hidden = false;
    progress.innerHTML = '<div id="ps-cln-pa-host"></div>';
    mountProgressActivity("ps-cln-pa-host", {
      status: "running",
      mode: "indeterminate",
      current: message || "Working\u2026",
      log_tail: []
    }, { id: CLN_PA_ID, hideLog: true });
    const confirmBtn = document.getElementById("ps-cln-confirm");
    const cancelBtn = document.getElementById("ps-cln-cancel");
    if (confirmBtn)
      confirmBtn.hidden = true;
    if (cancelBtn)
      cancelBtn.hidden = true;
  }
  function _psCleanupModalShowReview(opts) {
    const review = document.getElementById("ps-cln-review");
    const progress = document.getElementById("ps-cln-progress");
    if (progress) {
      progress.hidden = true;
      progress.innerHTML = "";
    }
    if (review)
      review.hidden = false;
    const items = opts.items || [];
    const shown = items.slice(0, 60);
    const more = items.length - shown.length;
    const summaryEl = document.getElementById("ps-cln-summary");
    if (summaryEl)
      summaryEl.textContent = opts.summary || "";
    const listEl = document.getElementById("ps-cln-list");
    if (listEl) {
      if (!items.length) {
        listEl.innerHTML = '<li style="color:var(--text-muted)">' + escHtml(opts.emptyMsg || "Nothing to clean.") + "</li>";
      } else {
        listEl.innerHTML = shown.map((f) => "<li>" + escHtml(String(f)) + "</li>").join("") + (more > 0 ? '<li style="color:var(--text-muted)">\u2026 and ' + more + " more</li>" : "");
      }
    }
    _psCleanupConfirmFn = opts.onConfirm || null;
    const confirmBtn = document.getElementById("ps-cln-confirm");
    const doneBtn = document.getElementById("ps-cln-done");
    const cancelBtn = document.getElementById("ps-cln-cancel");
    if (confirmBtn) {
      const canConfirm = !!(items.length && opts.onConfirm);
      confirmBtn.hidden = !canConfirm;
      confirmBtn.disabled = !canConfirm;
      confirmBtn.textContent = opts.confirmLabel || "Confirm";
    }
    if (doneBtn)
      doneBtn.hidden = true;
    if (cancelBtn)
      cancelBtn.hidden = false;
  }
  function _psCleanupModalShowDone(message) {
    _psCleanupConfirmFn = null;
    _psCleanupBusy = false;
    const summaryEl = document.getElementById("ps-cln-summary");
    if (summaryEl)
      summaryEl.textContent = message || "Done.";
    const listEl = document.getElementById("ps-cln-list");
    if (listEl)
      listEl.innerHTML = "";
    const confirmBtn = document.getElementById("ps-cln-confirm");
    const doneBtn = document.getElementById("ps-cln-done");
    const cancelBtn = document.getElementById("ps-cln-cancel");
    if (confirmBtn)
      confirmBtn.hidden = true;
    if (cancelBtn)
      cancelBtn.hidden = true;
    if (doneBtn)
      doneBtn.hidden = false;
    unmountProgressActivity("ps-cln-pa-host");
    const progress = document.getElementById("ps-cln-progress");
    if (progress) {
      progress.hidden = true;
      progress.innerHTML = "";
    }
  }
  function _psCleanupModalShowError(message) {
    _psCleanupBusy = false;
    _psCleanupConfirmFn = null;
    const err = document.getElementById("ps-cln-error");
    if (err) {
      err.textContent = message || "Something went wrong.";
      err.classList.remove("hidden");
    }
    const confirmBtn = document.getElementById("ps-cln-confirm");
    const cancelBtn = document.getElementById("ps-cln-cancel");
    if (confirmBtn)
      confirmBtn.hidden = true;
    if (cancelBtn)
      cancelBtn.hidden = false;
    unmountProgressActivity("ps-cln-pa-host");
  }
  async function _psCleanupModalConfirm() {
    if (!_psCleanupConfirmFn || _psCleanupBusy)
      return;
    _psCleanupBusy = true;
    const confirmBtn = document.getElementById("ps-cln-confirm");
    if (confirmBtn) {
      confirmBtn.disabled = true;
      confirmBtn.textContent = "Working\u2026";
    }
    _psCleanupModalLoading("Applying\u2026");
    try {
      const msg = await _psCleanupConfirmFn((line, kind) => {
        appendProgressActivityLog("ps-cln-pa-host", line, kind === "err" ? "fail" : "dispatch", { id: CLN_PA_ID });
      });
      _psCleanupModalShowDone(msg || "Done.");
    } catch (e) {
      _psCleanupLog("cleanup", e.message || String(e), "err");
      _psCleanupModalShowError(e.message || String(e));
    }
  }
  async function _psCleanupPreviewFlow(tag, title, fetchPreview, buildReview) {
    if (_psCleanupBusy)
      return;
    _psCleanupStatus("");
    _psCleanupLog(tag, "Starting preview\u2026", "step");
    _psCleanupModalOpen(title);
    _psCleanupModalLoading("Scanning\u2026");
    try {
      const data = await fetchPreview();
      const review = buildReview(data);
      _psCleanupLog(tag, review.logMsg || "Preview ready", "ok", review.logData);
      _psCleanupModalShowReview(review);
    } catch (e) {
      const msg = e.message || String(e);
      _psCleanupLog(tag, msg, "err");
      _psCleanupStatus("Preview failed: " + msg);
      _psCleanupModalShowError(msg);
    }
  }
  async function _sprintCleanupPost(dryRun) {
    const slug2 = _psProjectSlug();
    if (!slug2)
      throw new Error("Project not loaded \u2014 switch to Settings again.");
    const resp = await fetch("/api/maintenance/sprints/cleanup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ project: slug2, dry_run: dryRun })
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "HTTP " + resp.status);
    }
    return resp.json();
  }
  async function _testFilesCleanupPost(dryRun) {
    const slug2 = _psProjectSlug();
    if (!slug2)
      throw new Error("Project not loaded \u2014 switch to Settings again.");
    const resp = await fetch("/api/maintenance/tests/cleanup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ project: slug2, keep: 100, dry_run: dryRun })
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "HTTP " + resp.status);
    }
    return resp.json();
  }
  async function sprintCleanupPreview() {
    await _psCleanupPreviewFlow("sprint-files", "Archive stale sprint runtime files", () => _sprintCleanupPost(true), (data) => {
      const files = data && data.archived || [];
      return {
        logMsg: files.length ? files.length + " file(s) to archive" : "Nothing to archive",
        logData: { count: files.length },
        title: "Archive stale sprint runtime files",
        summary: files.length ? files.length + " file(s) will be archived." : "",
        items: files,
        emptyMsg: "No stale runtime files to archive.",
        confirmLabel: "Archive " + files.length,
        onConfirm: async (log) => {
          if (log)
            log("Archiving sprint runtime files\u2026", "step");
          const r = await _sprintCleanupPost(false);
          const n = r && r.archived ? r.archived.length : 0;
          const kept = r && typeof r.kept_count === "number" ? r.kept_count : "?";
          _psCleanupLog("sprint-files", "Archived " + n + " file(s)", "ok", { kept_count: kept });
          _psCleanupStatus("Archived " + n + " file(s); " + kept + " kept in place.");
          return "Archived " + n + " file(s); " + kept + " kept.";
        }
      };
    });
  }
  async function testFilesCleanupPreview() {
    await _psCleanupPreviewFlow("test-files", "Clean old test files", () => _testFilesCleanupPost(true), (data) => {
      const files = data && data.remove || [];
      return {
        logMsg: files.length ? files.length + " test file(s) to remove" : "No old test files",
        logData: { remove: files.length, kept: data && data.kept_count || 0 },
        title: "Clean old test files",
        summary: "Keeping " + (data && data.kept_count || 0) + " newest of " + (data && data.total_count || 0) + " test files (git recency).",
        items: files,
        emptyMsg: "No old test files to remove.",
        confirmLabel: "Delete " + files.length,
        onConfirm: async (log) => {
          if (log)
            log("Deleting old test files\u2026", "step");
          const r = await _testFilesCleanupPost(false);
          const n = r && r.deleted ? r.deleted.length : 0;
          _psCleanupLog("test-files", "Deleted " + n + " test file(s)", "ok", { kept: r && r.kept_count || 0 });
          _psCleanupStatus("Deleted " + n + " test file(s); kept " + (r && r.kept_count || 0) + ".");
          return "Deleted " + n + " test file(s); kept " + (r && r.kept_count || 0) + ".";
        }
      };
    });
  }
  async function psStaleBranchesScan() {
    const repo = _psProjectRepo();
    if (!repo) {
      _psCleanupLog("branches", "Project repo not loaded", "err");
      _psCleanupStatus("Project repo not loaded.");
      return;
    }
    if (_psCleanupBusy)
      return;
    _psCleanupStatus("");
    _psCleanupLog("branches", "Scanning remote for stale branches\u2026", "step");
    _psCleanupModalOpen("Scan stale branches");
    _psCleanupModalLoading("Scanning remote\u2026");
    _psCleanupBusy = true;
    const btn = document.getElementById("ps-stale-scan-btn");
    if (btn)
      btn.disabled = true;
    try {
      const resp = await fetch("/scan-stale-branches?repo=" + encodeURIComponent(repo));
      if (!resp.ok)
        throw new Error("HTTP " + resp.status);
      const data = await resp.json();
      const branches = (data.branches || []).map((b) => b.branch || b);
      if (typeof _histScanStale === "function")
        await _histScanStale();
      _psCleanupLog("branches", "Scan complete", "ok", { count: branches.length });
      _psCleanupStatus(branches.length ? branches.length + " stale branch(es) found." : "No stale branches found.");
      _psCleanupModalShowReview({
        title: "Scan stale branches",
        summary: branches.length ? branches.length + " feature branch(es) flagged on History rows." : "No leftover feature branches on the remote.",
        items: branches,
        emptyMsg: "No stale branches found.",
        confirmLabel: "",
        onConfirm: null
      });
      const confirmBtn = document.getElementById("ps-cln-confirm");
      const doneBtn = document.getElementById("ps-cln-done");
      if (confirmBtn)
        confirmBtn.hidden = true;
      if (doneBtn)
        doneBtn.hidden = false;
      _psCleanupBusy = false;
    } catch (e) {
      const msg = e.message || String(e);
      _psCleanupLog("branches", msg, "err");
      _psCleanupStatus("Scan failed: " + msg);
      _psCleanupModalShowError(msg);
    } finally {
      if (btn)
        btn.disabled = false;
      _psCleanupBusy = false;
    }
  }
  async function psPruneMergedBranches() {
    const repo = _psProjectRepo();
    if (!repo) {
      _psCleanupLog("branches", "Project repo not loaded", "err");
      _psCleanupStatus("Project repo not loaded.");
      return;
    }
    await _psCleanupPreviewFlow("branches", "Prune merged feature branches", async () => {
      const scanResp = await fetch("/scan-stale-branches?repo=" + encodeURIComponent(repo));
      if (!scanResp.ok)
        throw new Error("HTTP " + scanResp.status);
      const scanData = await scanResp.json();
      const branches = (scanData.branches || []).map((b) => b.branch || b);
      if (!branches.length)
        return { toDelete: [], skipped: [], branches: [] };
      const dryResp = await fetch("/cleanup-stale-branches", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repo, branches, confirm: false })
      });
      if (!dryResp.ok)
        throw new Error("HTTP " + dryResp.status);
      const plan = await dryResp.json();
      return {
        toDelete: plan.to_delete || [],
        skipped: plan.skipped_unmerged || [],
        branches
      };
    }, (plan) => {
      const toDelete = plan.toDelete || [];
      const skipped = plan.skipped || [];
      return {
        logMsg: toDelete.length ? toDelete.length + " merged branch(es) to delete" : "No merged branches to delete",
        logData: { delete: toDelete.length, skipped: skipped.length },
        title: "Prune merged feature branches",
        summary: skipped.length ? skipped.length + " unmerged branch(es) skipped \u2014 never deleted." : "Only fully-merged branches are deleted.",
        items: toDelete,
        emptyMsg: "No merged branches to delete.",
        confirmLabel: "Delete " + toDelete.length,
        onConfirm: async (log) => {
          if (log)
            log("Deleting merged branches\u2026", "step");
          const resp = await fetch("/cleanup-stale-branches", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ repo, branches: plan.branches, confirm: true })
          });
          if (!resp.ok)
            throw new Error("HTTP " + resp.status);
          const result = await resp.json();
          const deleted = (result.deleted || []).length;
          const failed = (result.failed || []).length;
          if (typeof _histScanStale === "function")
            await _histScanStale();
          _psCleanupLog("branches", "Deleted " + deleted + " branch(es)", failed ? "err" : "ok", { failed });
          _psCleanupStatus("Deleted " + deleted + " merged branch" + (deleted !== 1 ? "es" : "") + (failed ? " (" + failed + " failed)" : "") + ".");
          return "Deleted " + deleted + " merged branch" + (deleted !== 1 ? "es" : "") + (failed ? " (" + failed + " failed)" : "") + ".";
        }
      };
    });
  }
  async function psCleanupModalConfirm() {
    await _psCleanupModalConfirm();
  }
  function sprintCleanupConfirm() {
  }
  function testFilesCleanupConfirm() {
  }
  function _psCleanupPaneClose() {
  }
  function _psCleanupPaneConfirm() {
  }

  // apps/dashboard/static/src/run/run-dates.js
  var TZ = "Asia/Bangkok";
  var _MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function parseTs(v) {
    if (v === null || v === void 0 || v === "")
      return null;
    let s = v;
    if (typeof s === "string") {
      s = s.trim();
      if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?$/.test(s))
        s += "Z";
    }
    const t = v instanceof Date ? v.getTime() : typeof s === "number" ? s : Date.parse(s);
    return Number.isFinite(t) ? t : null;
  }
  function _parts(t) {
    const out = {};
    for (const p of new Intl.DateTimeFormat("en-GB", { timeZone: TZ, day: "2-digit", month: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(new Date(t)))
      out[p.type] = p.value;
    return out;
  }
  function fmtClock(v) {
    const t = parseTs(v);
    if (t === null)
      return "";
    const p = _parts(t);
    return `${p.hour}:${p.minute}`;
  }
  function fmtDate(v, now = Date.now()) {
    const t = parseTs(v);
    if (t === null)
      return "";
    const diff = now - t;
    if (diff < 0 || diff < 6e4)
      return "just now";
    if (diff < 36e5)
      return `${Math.floor(diff / 6e4)} min ago`;
    if (diff < 864e5)
      return `${Math.floor(diff / 36e5)} h ago`;
    const p = _parts(t);
    return `${Number(p.day)} ${_MON[Number(p.month) - 1]} ${p.hour}:${p.minute}`;
  }

  // apps/dashboard/static/src/design/components.js
  var CHIP_STATES = ["running", "done", "failed", "waiting", "idle"];
  function esc(v) {
    return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  }
  function sentenceCase(s) {
    const t = String(s ?? "").trim();
    return t ? t.charAt(0).toUpperCase() + t.slice(1).toLowerCase() : "";
  }
  function Chip({ state = "idle", label } = {}) {
    const s = CHIP_STATES.includes(state) ? state : "idle";
    return `<span class="ds-chip ds-chip--${s}">${esc(sentenceCase(label ?? s))}</span>`;
  }

  // apps/dashboard/static/src/deploy/deploy-ui.js
  function deployChipState(status) {
    const s = String(status ?? "").toLowerCase();
    if (s === "running" || s === "building" || s === "queued" || s === "deploying")
      return "running";
    if (s === "live" || s === "success" || s === "done")
      return "done";
    if (s === "failed" || s === "failure" || s === "error")
      return "failed";
    if (s === "waiting" || s === "pending")
      return "waiting";
    return "idle";
  }
  function deployChipHtml(status, id) {
    const html = Chip({ state: deployChipState(status), label: status || "idle" });
    return html.replace("<span ", `<span${id ? ` id="${id}"` : ""} role="status" aria-live="polite" `);
  }
  function deployDate(ts, now) {
    if (!ts)
      return "\u2014";
    return fmtDate(ts, now) || String(ts);
  }
  function confirmThen(confirmFn, message, action) {
    if (!confirmFn(message))
      return false;
    action();
    return true;
  }

  // apps/dashboard/static/src/bulk-create/create-ui.js
  function pickRepo(repos, currentSlug) {
    const list = (repos || []).filter(Boolean);
    return list.find((r) => String(r).split("/").pop() === currentSlug) || list[0] || "";
  }
  function rejectedBlockHtml(tickets) {
    const rej = (tickets || []).filter((t) => t && t.state === "rejected_human");
    if (!rej.length)
      return "";
    const items = rej.map((t) => {
      const steps = (t.human_steps || []).map((s) => `<li>${esc(s)}</li>`).join("");
      return `<div class="ds-card bc-rej-item" data-index="${esc(t.index)}"><b>${esc(t.title || String(t.prompt || "").slice(0, 120))}</b><div class="bc-rejected-reason">${esc(t.human_reason || t.error || "")}</div>` + (steps ? `<ul class="bc-rejected-steps">${steps}</ul>` : "") + "</div>";
    }).join("");
    return `<section class="bc-rej-block" data-ref="m.create-rejected" role="region" aria-label="Needs a human: not ticketed"><div class="bc-rej-head">Needs a human: not ticketed \xB7 ${rej.length}</div>${items}</section>`;
  }
  function draftCheckboxHtml(index, selected) {
    return `<input type="checkbox" class="bc-draft-check" id="bc-check-${esc(index)}" aria-label="Include draft"${selected ? " checked" : ""} onchange="_bcDraftCheckChange(${Number(index)}, this.checked)">`;
  }

  // apps/dashboard/static/src/settings/estimation.js
  var SUGGEST_THRESHOLD = 0.2;
  function shouldShowSuggestion(suggested, current) {
    if (typeof suggested !== "number" || typeof current !== "number")
      return false;
    if (!Number.isFinite(suggested) || !Number.isFinite(current) || current <= 0)
      return false;
    return Math.abs(suggested - current) / current > SUGGEST_THRESHOLD;
  }

  // apps/dashboard/static/src/sprint-board/state.js
  globalThis._rrLabel ??= null;
  globalThis._rrVersionedLabel ??= null;
  globalThis._fsLabel ??= null;
  globalThis._fsPreview ??= null;
  globalThis._fsActiveJob ??= null;
  globalThis._bcLabel ??= null;
  globalThis._bcPreview ??= null;
  globalThis._pfCurrentLabel ??= null;
  globalThis._pfCurrentRepo ??= null;
  globalThis._pfState ??= "idle";
  globalThis._pfDagData ??= null;
  globalThis._pfWarnings ??= null;
  globalThis._pfCycle ??= null;
  globalThis._pfFlags ??= null;
  globalThis._pfSelectedIds ??= /* @__PURE__ */ new Set();
  globalThis._pfUseClineFollowups ??= false;
  globalThis._pfXLSuggestions ??= [];
  globalThis._pfStrictXLGate ??= false;
  globalThis._pfXLMinutesSaved ??= 0;
  globalThis._smgmtMoveLock ??= false;
  globalThis._smgmtGhostNextNum ??= null;

  // apps/dashboard/static/src/sprint-board/autopilot-sheet.js
  var TOKEN_KEY = "commander_api_token";
  var COLORS = ["#3B82F6", "#8B5CF6", "#F59E0B", "#10B981", "#EC4899"];
  var esc2 = (s) => String(s == null ? "" : s).replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]
  );
  function sprintNum(label) {
    const m = /(\d+(?:\.\d+)?)$/.exec(label || "");
    return m ? m[1] : String(label || "");
  }
  function chipFor(row) {
    if (row.readiness === "running_joins_first")
      return { text: "Running \xB7 joins as first", kind: "running" };
    if (row.readiness === "fix_first") {
      const r = row.reason || "";
      const text = r === "missing acceptance criteria" ? "Missing AC \xB7 fix first" : r ? r + " \xB7 fix first" : "Fix first";
      return { text, kind: "warn" };
    }
    if (row.readiness === "excluded")
      return { text: row.reason || "Not ready", kind: "excluded" };
    return { text: "Ready", kind: "ready" };
  }
  function selectedProjects(groups) {
    return groups.filter((g) => g.included).map((g) => ({ project: g.project, sprints: g.rows.filter((r) => r.checked).map((r) => r.label) })).filter((p) => p.sprints.length);
  }
  function countSprints(groups) {
    return selectedProjects(groups).reduce((n, p) => n + p.sprints.length, 0);
  }
  function buildPolicy(st) {
    return {
      stop_at: st.stopAt,
      repairs: { L0: !!st.repairs.L0, L1: !!st.repairs.L1, L2: !!st.repairs.L2, L3_fixer: !!st.repairs.L3_fixer },
      max_attempts_per_ticket: Number(st.limits.attempts),
      max_quarantines_per_queue: Number(st.limits.quarantines),
      max_reverts_per_sprint: Number(st.limits.reverts)
    };
  }
  function requestBody(st) {
    return { projects: selectedProjects(st.groups), policy: buildPolicy(st) };
  }
  function stopDate(stopAt, now = /* @__PURE__ */ new Date()) {
    const [h, m] = String(stopAt || "07:00").split(":").map(Number);
    const d = new Date(now);
    d.setHours(h || 0, m || 0, 0, 0);
    if (d <= now)
      d.setDate(d.getDate() + 1);
    return d;
  }
  function laneBlocks(lane, now, stop) {
    const span = Math.max(1, stop - now);
    return (lane || []).map((b) => {
      const s = Math.max(0, (new Date(b.start) - now) / span * 100);
      const e = Math.min(100, (new Date(b.end) - now) / span * 100);
      return { sprint: b.sprint, left: s, width: Math.max(0, e - s) };
    });
  }
  function hhmm(d) {
    return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
  }
  function getToken() {
    try {
      return globalThis.localStorage.getItem(TOKEN_KEY) || "";
    } catch (_) {
      return "";
    }
  }
  async function api(fetchFn, url, body, write) {
    const headers = { "Content-Type": "application/json" };
    if (write && getToken())
      headers.Authorization = "Bearer " + getToken();
    const r = await fetchFn(url, { method: "POST", headers, body: JSON.stringify(body) });
    const j = await r.json().catch(() => null);
    if (!r.ok) {
      const d = j && j.detail;
      const msg = typeof d === "string" ? d : r.status === 401 || r.status === 403 ? "API token missing or invalid" : "Request failed";
      throw new Error(msg);
    }
    return j;
  }
  async function loadDefaults(fetchFn = globalThis.fetch) {
    let d = {};
    try {
      const r = await fetchFn("/api/autopilot/defaults");
      if (r.ok)
        d = await r.json();
    } catch (_) {
    }
    const rp = d.repairs || {};
    return {
      stopAt: d.stop_at || "07:00",
      repairs: { L0: rp.L0 !== false, L1: rp.L1 !== false, L2: rp.L2 !== false, L3_fixer: rp.L3_fixer !== false },
      limits: {
        attempts: d.max_attempts_per_ticket || 3,
        quarantines: d.max_quarantines_per_queue || 20,
        reverts: d.max_reverts_per_sprint || 2
      }
    };
  }
  function mergePreview(groups, resp) {
    const byProject = new Map((resp.queues || []).map((q) => [q.project, q]));
    groups.forEach((g) => {
      const q = byProject.get(g.project);
      if (!q)
        return;
      const info = new Map(q.sprints.map((s) => [s.label, s]));
      g.rows.forEach((r) => {
        const s = info.get(r.label);
        if (s) {
          r.readiness = s.readiness;
          r.reason = s.reason;
        }
      });
    });
    return groups;
  }
  function groupsFromPreview(resp, names = {}) {
    return (resp.queues || []).map((q, i) => {
      const rows = q.sprints.map((s) => ({
        label: s.label,
        readiness: s.readiness,
        reason: s.reason || "",
        checked: s.readiness !== "excluded"
      }));
      const runnable = rows.some((r) => r.checked);
      return {
        project: q.project,
        name: names[q.project] || q.project.split("/").pop(),
        color: COLORS[i % COLORS.length],
        rows,
        included: runnable,
        notReadyReason: runnable ? "" : rows[0] && rows[0].reason || "no ready sprints"
      };
    });
  }
  function rowHtml(g, r, i) {
    const chip2 = chipFor(r), running = r.readiness === "running_joins_first";
    const cls = {
      ready: "background:#DCFCE7;color:#166534",
      warn: "background:#FEF3C7;color:#92400E",
      running: "background:#DBEAFE;color:#1E40AF",
      excluded: "background:#F4F4F5;color:#52525B"
    }[chip2.kind];
    return `<div class="aps-row" data-ref="ap.queue-row" data-project="${esc2(g.project)}" data-label="${esc2(r.label)}"${running ? "" : ' draggable="true"'}>
    <span class="aps-grip" aria-hidden="true">\u22EE\u22EE</span>
    <input type="checkbox" data-act="row" ${r.checked ? "checked" : ""}${running ? " disabled" : ""} aria-label="${running ? "Sprint " + esc2(sprintNum(r.label)) + " already running" : "Include Sprint " + esc2(sprintNum(r.label))}">
    <span class="aps-mono aps-dim" style="width:14px">${i + 1}</span><b>Sprint ${esc2(sprintNum(r.label))}</b>
    <span class="aps-chip" style="${cls};margin-left:auto">${esc2(chip2.text)}</span></div>`;
  }
  function queuesHtml(st) {
    return st.groups.map((g) => {
      const head = `<div class="aps-row aps-grp"><input type="checkbox" data-act="group" ${g.included ? "checked" : ""}${g.rows.some((r) => r.readiness !== "excluded") ? "" : " disabled"} aria-label="Include ${esc2(g.name)}">
      <span class="aps-sw" style="background:${g.color}"></span><b>${esc2(g.name)}</b>
      <span class="aps-dim">${g.rows.filter((r) => r.checked).length} sprints</span></div>`;
      if (!g.included && !g.rows.some((r) => r.readiness !== "excluded")) {
        return `<div data-project-group="${esc2(g.project)}">${head.replace('class="aps-row aps-grp"', 'class="aps-row aps-grp aps-off"')}
        <div class="aps-row aps-off">Not ready: ${esc2(g.notReadyReason)} <span style="margin-left:auto">excluded</span></div></div>`;
      }
      return `<div data-project-group="${esc2(g.project)}">${head}${g.rows.map((r, i) => rowHtml(g, r, i)).join("")}</div>`;
    }).join("");
  }
  function estimateHtml(st, now = /* @__PURE__ */ new Date()) {
    const stop = stopDate(st.stopAt, now);
    const lanes = st.preview && st.preview.est_lanes || {};
    const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => hhmm(new Date(now.getTime() + (stop - now) * f)));
    const rows = st.groups.filter((g) => g.included && lanes[g.project]).map((g) => {
      const blocks = laneBlocks(lanes[g.project], now, stop).map((b, i) => `<div title="Sprint ${esc2(sprintNum(b.sprint))}" style="position:absolute;left:${b.left}%;width:${b.width}%;top:0;bottom:0;background:${g.color};opacity:${i % 2 ? 0.6 : 1}"></div>`).join("");
      return `<span style="font-weight:600">${esc2(g.name)}</span><div class="aps-lane">${blocks}</div>`;
    }).join("");
    return `<div class="aps-sec">Estimated night</div><div class="aps-est">
    <span></span><div class="aps-axis aps-mono">${ticks.map((t) => `<span>${t}</span>`).join("")}</div>${rows}</div>
    <div class="aps-note">Queues share the ICA slots, so some steps wait for a free slot. Estimates include that.</div>`;
  }
  var SWITCHES = [
    ["L0", "Retry infra failures, re-run held gates"],
    ["L1", "Quarantine tests already failing on develop, or flaky"],
    ["L2", "Retry tickets, revert the ticket that broke the suite"],
    ["L3_fixer", "Fixer agent for small fixes (\u2264 200 lines)"]
  ];
  function switchesHtml(st, only) {
    return SWITCHES.filter(([k]) => !only || k === only).map(([k, t]) => `<label class="aps-row"><span style="flex:1">${esc2(t)}</span><input type="checkbox" role="switch" data-switch="${k}" ${st.repairs[k] ? "checked" : ""}></label>`).join("");
  }
  function limitsHtml(st) {
    const f = (k, t) => `<label class="aps-lim">${t}<input type="number" min="1" data-limit="${k}" value="${esc2(st.limits[k])}"></label>`;
    return `<details data-ref="ap.limits" class="aps-box"><summary><b>Limits</b> <span class="aps-dim">\xB7 ${esc2(st.limits.attempts)} attempts per ticket \xB7 ${esc2(st.limits.quarantines)} quarantines per queue \xB7 ${esc2(st.limits.reverts)} reverts per sprint</span></summary>
    <div class="aps-limits">${f("attempts", "Attempts per ticket")}${f("quarantines", "Quarantines per queue")}${f("reverts", "Reverts per sprint")}</div></details>`;
  }
  function stopHtml(st) {
    return `<div data-ref="ap.stop"><div class="aps-sec">Stop</div><label class="aps-box aps-inline">Stop starting new work at
    <input type="time" data-act="stop" value="${esc2(st.stopAt)}"></label>
    <div class="aps-note">The current step always finishes. Also pauses at 90% usage. A project's queue stops if a sprint merges nothing.</div></div>`;
  }
  var FOOT_INFO = "Merges into develop: yes \xB7 UAT deploy: no \xB7 Sign-off: you, in the morning<br>Notifies you on stop, parked tickets and the morning report.";
  function startLabel(st) {
    const n = countSprints(st.groups);
    return `Start autopilot \xB7 ${n} sprint${n === 1 ? "" : "s"}`;
  }
  function sheetHtml(st) {
    return `<div class="aps-scrim" data-act="close"></div>
  <section data-ref="ap.sheet" class="aps-sheet" role="dialog" aria-modal="true" aria-label="Run overnight">
    <header class="aps-head"><div style="flex:1"><h2>Run overnight</h2><p>Autopilot runs each project's sprints in order, repairs small failures, merges green sprints into develop and leaves UAT sign-off for the morning. Nothing touches master or prd.</p></div>
    <button type="button" class="aps-btn" data-act="close" aria-label="Close" style="border:0">\u2715</button></header>
    <div class="aps-body">
      <div data-ref="ap.queues"><div class="aps-sec">Queues \xB7 one per project, run in parallel</div><div class="aps-box aps-list" data-slot="queues">${queuesHtml(st)}</div></div>
      <div data-ref="ap.estimate" data-slot="estimate">${estimateHtml(st)}</div>
      <div class="aps-two">${stopHtml(st)}
        <div data-ref="ap.repair-switches"><div class="aps-sec">Automatic repairs</div><div class="aps-box">${switchesHtml(st)}</div></div></div>
      ${limitsHtml(st)}
      <div class="aps-err" role="alert" hidden></div>
    </div>
    <footer data-ref="ap.footer" class="aps-foot"><div class="aps-note" style="margin:0">${FOOT_INFO}</div>
      <button type="button" class="aps-btn" data-act="close" style="margin-left:auto">Cancel</button>
      <button type="button" class="aps-btn aps-pri" data-act="start">${esc2(startLabel(st))}</button></footer></section>`;
  }
  function dispatchSheetHtml(st, ctx) {
    const n = sprintNum(ctx.label);
    const queue = st.autopilot ? `<div data-ref="ap.m-queue" class="aps-box aps-queue">
      <div class="aps-list" data-slot="queues">${queuesHtml(st)}</div>
      ${stopHtml(st)}<div class="aps-box" style="margin-top:8px">${switchesHtml(st, "L3_fixer")}</div></div>` : "";
    const confirm2 = st.autopilot ? startLabel(st) : "Run Sprint " + n;
    return `<div class="aps-scrim" data-act="close"></div>
  <section data-ref="dispatch.sheet" class="aps-sheet aps-narrow" role="dialog" aria-modal="true" aria-label="Run Sprint ${esc2(n)}">
    <header class="aps-head"><div style="flex:1"><h2>Run Sprint ${esc2(n)}</h2></div>
    <button type="button" class="aps-btn" data-act="close" aria-label="Close" style="border:0">\u2715</button></header>
    <div class="aps-body">
      <label data-ref="ap.m-checkbox" class="aps-box aps-inline"><input type="checkbox" data-act="autopilot" ${st.autopilot ? "checked" : ""}>
        <span><b>Autopilot (overnight)</b><br><span class="aps-dim">Run this project's ready sprints in order, repair small failures, merge green sprints into develop.</span></span></label>
      ${queue}<div class="aps-err" role="alert" hidden></div></div>
    <footer class="aps-foot"><button type="button" class="aps-btn" data-act="close" style="margin-left:auto">Cancel</button>
      <button type="button" class="aps-btn aps-pri" data-act="confirm">${esc2(confirm2)}</button></footer></section>`;
  }
  var CSS2 = `.aps-root{position:fixed;inset:0;z-index:2000;font:13px/1.4 Inter,system-ui,sans-serif;color:#18181B}
.aps-scrim{position:absolute;inset:0;background:rgba(24,24,27,.42)}
.aps-sheet{position:absolute;left:50%;top:40px;transform:translateX(-50%);width:min(760px,calc(100% - 32px));max-height:calc(100vh - 80px);background:#fff;border-radius:14px;box-shadow:0 24px 64px rgba(0,0,0,.25);display:flex;flex-direction:column}
.aps-narrow{width:min(560px,calc(100% - 32px))}
.aps-head{padding:20px 24px 14px;border-bottom:1px solid #E4E4E7;display:flex;gap:12px}.aps-head h2{margin:0;font-size:19px}.aps-head p{margin:4px 0 0;color:#52525B}
.aps-body{padding:16px 24px;overflow:auto;display:flex;flex-direction:column;gap:18px}
.aps-foot{padding:14px 24px;border-top:1px solid #E4E4E7;display:flex;align-items:center;gap:12px;background:#FAFAFA;border-radius:0 0 14px 14px}
.aps-sec{font-size:12px;font-weight:600;color:#52525B;margin:0 0 8px}.aps-dim{color:#71717A}.aps-mono{font-family:'JetBrains Mono',ui-monospace,monospace}
.aps-box{border:1px solid #E4E4E7;border-radius:10px;padding:10px 12px}.aps-list{padding:0;overflow:hidden}
.aps-row{display:flex;align-items:center;gap:10px;padding:9px 12px;border-top:1px solid #F0F0F2}.aps-row:first-child{border-top:0}
.aps-grp{background:#FAFAFA}.aps-off{color:#71717A}.aps-grip{color:#A1A1AA;cursor:grab}.aps-row.aps-drop{box-shadow:inset 0 2px 0 #18181B}
.aps-sw{width:9px;height:9px;border-radius:2px;flex:none}
.aps-chip{font:500 11px Inter,sans-serif;padding:2px 8px;border-radius:999px;white-space:nowrap}
.aps-lane{height:10px;border-radius:5px;background:#E4E4E7;position:relative;overflow:hidden}
.aps-est{display:grid;grid-template-columns:90px minmax(0,1fr);gap:8px 12px;align-items:center;font-size:12px}
.aps-axis{display:flex;justify-content:space-between;color:#71717A}.aps-note{font-size:12px;color:#52525B;margin-top:6px;line-height:1.5}
.aps-two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}.aps-inline{display:flex;align-items:center;gap:10px}
.aps-limits{display:flex;gap:12px;margin-top:10px;flex-wrap:wrap}.aps-lim{display:flex;flex-direction:column;gap:4px;font-size:12px}.aps-lim input{width:90px}
.aps-btn{font:500 13px Inter,sans-serif;height:34px;padding:0 14px;border-radius:7px;border:1px solid #D4D4D8;background:#fff;cursor:pointer}
.aps-pri{background:#18181B;border-color:#18181B;color:#fff}.aps-btn[disabled]{opacity:.5;cursor:not-allowed}
.aps-err{color:#B91C1C}.aps-err[hidden]{display:none}.aps-queue{display:flex;flex-direction:column;gap:10px}
.plan-overnight-bar{display:flex;justify-content:flex-end;padding:0 0 10px}`;
  function createAutopilotSheet(deps = {}) {
    const doc = deps.doc || globalThis.document;
    const fetchFn = deps.fetch || ((...a) => globalThis.fetch(...a));
    const toast = deps.toast || ((m) => {
      if (typeof globalThis._smgmtShowToast === "function")
        globalThis._smgmtShowToast(m);
    });
    let root2 = null, st = null, ctx = null, seq = 0, timer = null, dragged = null;
    const q = (s) => root2 && root2.querySelector(s);
    const setErr = (m) => {
      const e = q(".aps-err");
      if (e) {
        e.textContent = m || "";
        e.hidden = !m;
      }
    };
    function paint() {
      if (!root2)
        return;
      const qs = q('[data-slot="queues"]');
      if (qs)
        qs.innerHTML = queuesHtml(st);
      const es = q('[data-slot="estimate"]');
      if (es)
        es.innerHTML = estimateHtml(st);
      const sb = q('[data-act="start"],[data-act="confirm"]');
      if (sb && !st.pending) {
        sb.textContent = ctx ? st.autopilot ? startLabel(st) : "Run Sprint " + sprintNum(ctx.label) : startLabel(st);
        const needTok = (!ctx || st.autopilot) && !getToken();
        sb.disabled = (!ctx || st.autopilot) && countSprints(st.groups) === 0 || needTok;
        sb.title = needTok ? "API token needed (set it once in this browser)" : "";
      }
    }
    async function refreshPreview() {
      const body = requestBody(st);
      if (!body.projects.length) {
        st.preview = null;
        paint();
        return;
      }
      const my = ++seq;
      try {
        const resp = await api(fetchFn, "/api/autopilot/preview", body, false);
        if (my !== seq || !st)
          return;
        st.preview = resp;
        mergePreview(st.groups, resp);
        setErr("");
        paint();
      } catch (e) {
        if (my === seq && st)
          setErr(e.message);
      }
    }
    function schedulePreview() {
      paint();
      if (timer)
        clearTimeout(timer);
      timer = setTimeout(refreshPreview, deps.debounceMs == null ? 250 : deps.debounceMs);
    }
    function close() {
      if (!root2)
        return;
      if (timer)
        clearTimeout(timer);
      doc.removeEventListener("keydown", onKey, true);
      root2.remove();
      root2 = null;
      st = null;
      ctx = null;
      seq++;
    }
    function onKey(ev) {
      if (ev.key === "Escape") {
        ev.preventDefault();
        close();
      }
    }
    async function start() {
      if (!st || st.pending)
        return false;
      const body = requestBody(st);
      if (!body.projects.length)
        return false;
      st.pending = true;
      setErr("");
      try {
        const res = await api(fetchFn, "/api/autopilot", body, true);
        close();
        toast("Autopilot started \xB7 " + body.projects.reduce((n, p) => n + p.sprints.length, 0) + " sprints");
        try {
          doc.dispatchEvent(new globalThis.CustomEvent("commander:autopilot-started", { detail: res }));
        } catch (_) {
        }
        if (deps.onStarted)
          deps.onStarted(res);
        return res;
      } catch (e) {
        if (st) {
          st.pending = false;
          setErr(e.message);
          paint();
        }
        return false;
      }
    }
    function onClick(ev) {
      const t = ev.target.closest && ev.target.closest("[data-act]");
      if (!t)
        return;
      const a = t.getAttribute("data-act");
      if (a === "close")
        close();
      else if (a === "start")
        start();
      else if (a === "confirm") {
        if (st.autopilot)
          start();
        else {
          const l = ctx.label;
          close();
          if (typeof globalThis.smgmtRunSprint === "function")
            globalThis.smgmtRunSprint(l, { confirmed: true });
        }
      }
    }
    function onChange(ev) {
      const t = ev.target, a = t.getAttribute && t.getAttribute("data-act");
      if (t.getAttribute && t.getAttribute("data-switch")) {
        st.repairs[t.getAttribute("data-switch")] = t.checked;
        schedulePreview();
        return;
      }
      if (t.getAttribute && t.getAttribute("data-limit")) {
        st.limits[t.getAttribute("data-limit")] = Math.max(1, parseInt(t.value, 10) || 1);
        schedulePreview();
        return;
      }
      if (a === "stop") {
        if (t.value)
          st.stopAt = t.value;
        schedulePreview();
        return;
      }
      if (a === "autopilot") {
        st.autopilot = t.checked;
        if (st.autopilot && !st.groups.length)
          loadDispatchQueue().then(rerender);
        else
          rerender();
        return;
      }
      const proj = t.closest && t.closest("[data-project-group]");
      if (!proj)
        return;
      const g = st.groups.find((x) => x.project === proj.getAttribute("data-project-group"));
      if (!g)
        return;
      if (a === "group") {
        g.included = t.checked;
        schedulePreview();
        return;
      }
      if (a === "row") {
        const row = g.rows.find((r) => r.label === t.closest("[data-label]").getAttribute("data-label"));
        if (row)
          row.checked = t.checked;
        schedulePreview();
      }
    }
    function onDragStart(ev) {
      const r = ev.target.closest && ev.target.closest("[data-ref='ap.queue-row']");
      if (r) {
        dragged = { project: r.dataset.project, label: r.dataset.label };
        if (ev.dataTransfer)
          ev.dataTransfer.effectAllowed = "move";
      }
    }
    function onDragOver(ev) {
      const r = ev.target.closest && ev.target.closest("[data-ref='ap.queue-row']");
      if (dragged && r && r.dataset.project === dragged.project)
        ev.preventDefault();
    }
    function onDrop(ev) {
      const r = ev.target.closest && ev.target.closest("[data-ref='ap.queue-row']");
      if (!dragged || !r || r.dataset.project !== dragged.project)
        return;
      ev.preventDefault();
      const g = st.groups.find((x) => x.project === dragged.project);
      if (g)
        moveRow(g, dragged.label, r.dataset.label);
      dragged = null;
      schedulePreview();
    }
    function rerender() {
      if (!root2)
        return;
      root2.innerHTML = ctx ? dispatchSheetHtml(st, ctx) : sheetHtml(st);
      paint();
      if (st.groups.length)
        refreshPreview();
    }
    function mount2() {
      if (root2)
        close();
      const s = doc.getElementById("aps-style");
      if (!s) {
        const el = doc.createElement("style");
        el.id = "aps-style";
        el.textContent = CSS2;
        doc.head.appendChild(el);
      }
      root2 = doc.createElement("div");
      root2.className = "aps-root";
      root2.addEventListener("click", onClick);
      root2.addEventListener("change", onChange);
      root2.addEventListener("dragstart", onDragStart);
      root2.addEventListener("dragover", onDragOver);
      root2.addEventListener("drop", onDrop);
      doc.addEventListener("keydown", onKey, true);
      doc.body.appendChild(root2);
    }
    async function projectNames() {
      try {
        const r = await fetchFn("/api/projects");
        const j = await r.json();
        return Object.fromEntries((j.projects || []).map((p) => [p.repo, p.name]));
      } catch (_) {
        return {};
      }
    }
    async function open() {
      const defaults = await loadDefaults(fetchFn);
      st = { ...defaults, groups: [], preview: null, pending: false };
      ctx = null;
      mount2();
      root2.innerHTML = sheetHtml(st);
      const names = await projectNames();
      const repos = Object.keys(names);
      try {
        const resp = await api(fetchFn, "/api/autopilot/preview", { projects: repos.map((p) => ({ project: p, sprints: "all_ready" })), policy: buildPolicy(st) }, false);
        if (!st)
          return root2;
        st.preview = resp;
        st.groups = groupsFromPreview(resp, names);
      } catch (e) {
        if (st)
          setErr(e.message);
      }
      rerender();
      return root2;
    }
    async function loadDispatchQueue() {
      const names = await projectNames();
      const resp = await api(fetchFn, "/api/autopilot/preview", { projects: [{ project: ctx.repo, sprints: "all_ready" }], policy: buildPolicy(st) }, false);
      if (!st)
        return;
      st.preview = resp;
      st.groups = groupsFromPreview(resp, names);
      const g = st.groups[0];
      if (g) {
        const i = g.rows.findIndex((r) => r.label === ctx.label);
        if (i > 0)
          g.rows.unshift(g.rows.splice(i, 1)[0]);
      }
    }
    async function openDispatch(label, repo) {
      const defaults = await loadDefaults(fetchFn);
      st = { ...defaults, groups: [], preview: null, pending: false, autopilot: false };
      ctx = { label, repo };
      mount2();
      root2.innerHTML = dispatchSheetHtml(st, ctx);
      paint();
      return root2;
    }
    return { open, openDispatch, close, start, state: () => st, root: () => root2 };
  }
  function moveRow(g, from, to) {
    const i = g.rows.findIndex((r) => r.label === from), j = g.rows.findIndex((r) => r.label === to);
    if (i < 0 || j < 0 || i === j || g.rows[i].readiness === "running_joins_first")
      return;
    const lock = g.rows[0].readiness === "running_joins_first" ? 1 : 0;
    g.rows.splice(Math.max(lock, j), 0, g.rows.splice(i, 1)[0]);
  }
  var _sheet = null;
  function smgmtOpenRunOvernight() {
    _sheet = _sheet || createAutopilotSheet();
    return _sheet.open();
  }
  function smgmtOpenDispatchSheet(label) {
    const repo = typeof globalThis._smgmtRepo === "function" ? globalThis._smgmtRepo() || "" : "";
    _sheet = _sheet || createAutopilotSheet();
    return _sheet.openDispatch(label, repo);
  }

  // apps/dashboard/static/src/sprint-board/preflight-cache.js
  var PREFLIGHT_TTL_MS = 6e4;
  var _entry = null;
  function preflightCacheClear() {
    _entry = null;
  }
  function preflightPrime(labels, repo, fetchFn = globalThis.fetch, now = Date.now()) {
    const key = [...labels].sort().join(",");
    if (_entry && _entry.repo === repo && now - _entry.at < PREFLIGHT_TTL_MS && labels.every((l) => _entry.labels.has(l)))
      return _entry.promise;
    const promise = fetchFn(
      `/api/preflight-batch?project=${encodeURIComponent(repo)}&labels=${encodeURIComponent(labels.join(","))}`
    ).then((r) => {
      if (!r.ok)
        throw new Error(`preflight ${r.status}`);
      return r.json();
    });
    _entry = { repo, key, at: now, labels: new Set(labels), promise };
    promise.catch(() => {
      if (_entry && _entry.promise === promise)
        _entry = null;
    });
    return promise;
  }
  async function preflightFor(label, repo, fetchFn = globalThis.fetch) {
    if (_entry && _entry.repo === repo && Date.now() - _entry.at < PREFLIGHT_TTL_MS && _entry.labels.has(label)) {
      return _entry.promise.then((m) => _unwrap(m, label));
    }
    return fetchFn(
      `/api/sprints/${encodeURIComponent(label)}/preflight?project=${encodeURIComponent(repo)}`
    ).then((r) => {
      if (!r.ok)
        throw new Error(`preflight ${r.status}`);
      return r.json();
    });
  }
  function _unwrap(map, label) {
    const v = map && map[label];
    if (!v || v.error)
      throw new Error(`preflight ${v ? v.error : "missing"}`);
    return v;
  }

  // apps/dashboard/static/src/sprint-board/planning-insights.js
  function _smgmtStaleEstimateHtml(stale) {
    if (!stale || stale.length === 0)
      return "";
    const count = stale.length;
    const ids = escHtml(stale.join(", "));
    return `<div class="pi-stale-row" role="status" aria-live="polite">
    <i class="ti ti-clock-exclamation pi-stale-icon" aria-hidden="true"></i>
    <span class="pi-stale-label">${count} stale estimate${count !== 1 ? "s" : ""}:</span>
    <span class="pi-stale-ids">${ids}</span>
  </div>`;
  }
  function _smgmtReadinessWarningHtml(ids, kind, text) {
    if (!ids || ids.length === 0)
      return "";
    const count = ids.length;
    return `<div class="pi-stale-row pi-${kind}-row" role="status" aria-live="polite">
    <i class="ti ti-alert-triangle pi-stale-icon" aria-hidden="true"></i>
    <span class="pi-stale-label">${count} ${escHtml(text)}:</span>
    <span class="pi-stale-ids">${escHtml(ids.join(", "))}</span>
  </div>`;
  }
  async function _smgmtLoadPlanningInsights2(orderedLabels) {
    const repo = _smgmtRepo();
    if (!repo)
      return;
    await Promise.all(orderedLabels.map(async (label) => {
      if (_smgmtRunningLabels.has(label))
        return;
      if (_smgmtFinishedLabels.has(label))
        return;
      const slot = document.getElementById(`pi-stale-${label}`);
      if (!slot || slot.dataset.loaded)
        return;
      try {
        slot.dataset.loaded = "1";
        const data = await preflightFor(label, repo);
        const w = data.warnings || {};
        const html = _smgmtStaleEstimateHtml(w.stale_estimates || []) + _smgmtReadinessWarningHtml(w.unestimated, "unestimated", "not estimated") + _smgmtReadinessWarningHtml(w.missing_ac, "missing-ac", "missing acceptance criteria");
        if (!html)
          return;
        slot.innerHTML = html;
      } catch (_) {
      }
    }));
  }

  // apps/dashboard/static/src/sprint-board/est-vs-actual.js
  function _fmtMin(minutes) {
    if (minutes == null)
      return "-";
    const m = Math.round(minutes);
    return m >= 60 ? `${(Math.abs(minutes) / 60).toFixed(1)}h` : `${m}m`;
  }
  function _fmtDelta(delta) {
    if (delta == null)
      return { text: "-", cls: "" };
    const abs = Math.abs(delta);
    const sign = delta < 0 ? "-" : "+";
    const text = `${sign}${abs >= 60 ? (abs / 60).toFixed(1) + "h" : Math.round(abs) + "m"}`;
    const cls = delta < -5 ? "pi-ev-under" : delta > 5 ? "pi-ev-over" : "pi-ev-on";
    return { text, cls };
  }
  function _smgmtEstVsActualSectionHtml(label, data) {
    const tickets = data && data.tickets || [];
    if (!tickets.length)
      return "";
    const safeLabel = escHtml(label);
    const jsLabel = "'" + String(label).replace(/\\/g, "\\\\").replace(/'/g, "\\'") + "'";
    const rows = tickets.map((t) => {
      const estStr = t.estimated_size ? `${_fmtMin(t.estimated_minutes)} (${escHtml(t.estimated_size)})` : _fmtMin(t.estimated_minutes);
      const actStr = _fmtMin(t.actual_elapsed_minutes);
      const { text: deltaText, cls: deltaCls } = _fmtDelta(t.delta_minutes);
      const statusCls = t.status === "done" ? "pi-ev-status-done" : t.status === "failed" ? "pi-ev-status-fail" : "pi-ev-status-skip";
      return `<div class="pi-ev-row">
      <span class="pi-ev-num">#${t.ticket_id}</span>
      <span class="pi-ev-title" title="${escHtml(t.title || "")}">${escHtml(t.title || "")}</span>
      <span class="pi-ev-est">${estStr}</span>
      <span class="pi-ev-act">${actStr}</span>
      <span class="pi-ev-delta ${deltaCls}">${escHtml(deltaText)}</span>
      <span class="pi-ev-status ${statusCls}">${escHtml(t.status || "-")}</span>
    </div>`;
    }).join("");
    return `<div class="pi-ev-section" id="pi-ev-section-${safeLabel}">
    <button class="pi-ev-toggle-btn" type="button"
            onclick="_smgmtToggleEstVsActual(${jsLabel})"
            aria-expanded="false"
            aria-controls="pi-ev-content-${safeLabel}">
      <i class="ti ti-chart-bar" aria-hidden="true"></i>
      Estimate vs Actual
      <i class="ti ti-chevron-down pi-ev-chevron" aria-hidden="true"></i>
    </button>
    <div class="pi-ev-content" id="pi-ev-content-${safeLabel}" style="display:none">
      <div class="pi-ev-header-row">
        <span class="pi-ev-num">Ticket</span>
        <span class="pi-ev-title">Title</span>
        <span class="pi-ev-est">Est</span>
        <span class="pi-ev-act">Actual</span>
        <span class="pi-ev-delta">Delta</span>
        <span class="pi-ev-status">Status</span>
      </div>
      ${rows}
    </div>
  </div>`;
  }
  function _smgmtToggleEstVsActual(label) {
    const content = document.getElementById(`pi-ev-content-${label}`);
    const btn = document.querySelector(`#pi-ev-section-${label} .pi-ev-toggle-btn`);
    const chevron = document.querySelector(`#pi-ev-section-${label} .pi-ev-chevron`);
    if (!content)
      return;
    const isExpanded = content.style.display !== "none";
    content.style.display = isExpanded ? "none" : "block";
    if (btn)
      btn.setAttribute("aria-expanded", String(!isExpanded));
    if (chevron) {
      chevron.classList.toggle("ti-chevron-down", isExpanded);
      chevron.classList.toggle("ti-chevron-up", !isExpanded);
    }
  }
  async function _smgmtLoadEstVsActual2(orderedLabels) {
    const repo = _smgmtRepo();
    if (!repo)
      return;
    await Promise.all(orderedLabels.map(async (label) => {
      if (_smgmtRunningLabels.has(label))
        return;
      if (!_smgmtFinishedLabels.has(label))
        return;
      const slot = document.getElementById(`pi-ev-${label}`);
      if (!slot || slot.dataset.loaded)
        return;
      try {
        const resp = await fetch(
          `/api/sprints/${encodeURIComponent(label)}/estimate-vs-actual?project=${encodeURIComponent(repo)}`
        );
        slot.dataset.loaded = "1";
        if (!resp.ok)
          return;
        const data = await resp.json();
        const html = _smgmtEstVsActualSectionHtml(label, data);
        if (html)
          slot.innerHTML = html;
      } catch (_) {
      }
    }));
  }

  // apps/dashboard/static/src/sprint-board/health-strip.js
  function _fmtPct(rate) {
    return Math.round((rate || 0) * 100) + "%";
  }
  function _fmtDur(minutes) {
    minutes = minutes || 0;
    return minutes < 60 ? Math.round(minutes) + "m" : (minutes / 60).toFixed(1) + "h";
  }
  function _sHealthBuildHtml(data) {
    const fpr = data && data.first_pass_rate || {};
    const rwr = data && data.rework_rate || {};
    const thr = data && data.throughput || {};
    if ((fpr.total_completed || 0) <= 0)
      return null;
    const fprPct = _fmtPct(fpr.rate);
    const rwrPct = _fmtPct(rwr.rate);
    const durStr = _fmtDur(thr.avg_sprint_length_minutes);
    return '<span class="shs-stat"><span class="shs-val">' + fprPct + '</span><span class="shs-label">first-pass</span></span><span class="shs-stat"><span class="shs-val">' + rwrPct + '</span><span class="shs-label">rework</span></span><span class="shs-stat"><span class="shs-val">' + durStr + '</span><span class="shs-label">avg sprint</span></span>';
  }
  function _sHealthStripRender(data) {
    const el = document.getElementById("sprint-health-strip");
    if (!el)
      return;
    const html = _sHealthBuildHtml(data);
    if (html === null) {
      el.hidden = true;
      return;
    }
    el.innerHTML = html;
    el.hidden = false;
  }
  function sprintHealthStripInit2(slug2) {
    if (!slug2)
      return;
    if (typeof window !== "undefined" && window._anlHealthData) {
      _sHealthStripRender(window._anlHealthData);
      return;
    }
    if (typeof window !== "undefined" && window._anlHealthPromise)
      return;
    const url = "/api/projects/" + encodeURIComponent(slug2) + "/analytics/metrics";
    const p = fetch(url).then(function(r) {
      return r.ok ? r.json() : null;
    }).then(function(d) {
      if (d) {
        if (typeof window !== "undefined")
          window._anlHealthData = d;
        _sHealthStripRender(d);
      }
      return d;
    }).catch(function() {
      return null;
    });
    if (typeof window !== "undefined")
      window._anlHealthPromise = p;
  }

  // apps/dashboard/static/src/sprint-board/plan-next.js
  async function _planNextRequest(repo, replace) {
    let res;
    try {
      res = await fetch("/api/sprints/plan-next", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project: repo, replace })
      });
    } catch (e) {
      _smgmtShowToast("Plan next sprint failed: " + e.message);
      return;
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      _smgmtShowToast("Plan next sprint failed: " + (data.detail || "HTTP " + res.status));
      return;
    }
    switch (data.status) {
      case "ok":
        await loadSprintMgmt();
        _smgmtShowToast(
          `Planned ${data.sprint_label} \xB7 ${(data.tickets || []).length} tickets (${data.total_minutes}m): pending sign-off`
        );
        break;
      case "no_milestone":
        _smgmtShowToast("No active milestone. Nothing to plan.");
        break;
      case "empty":
        _smgmtShowToast(data.reason || "No eligible tickets to plan.");
        break;
      case "conflict":
        if (window.confirm(
          `${data.reason}

Replace the existing draft (${data.existing_label})?`
        )) {
          await _planNextRequest(repo, true);
        }
        break;
      default:
        _smgmtShowToast("Plan next sprint: unexpected response.");
    }
  }
  async function smgmtPlanNextSprint() {
    if (globalThis._commanderFeatures && globalThis._commanderFeatures.planning !== true) {
      _smgmtShowToast("Plan next sprint is disabled.");
      return;
    }
    const repo = _smgmtRepo();
    if (!repo) {
      _smgmtShowToast("No project selected.");
      return;
    }
    const btn = document.getElementById("smgmt-plan-next-btn");
    if (btn) {
      btn.disabled = true;
      btn.classList.add("is-loading");
    }
    try {
      await _planNextRequest(repo, false);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.classList.remove("is-loading");
      }
    }
  }
  async function _smgmtLoadPendingSignoff() {
    if (globalThis._commanderFeatures && globalThis._commanderFeatures.signoff !== true)
      return;
    const repo = _smgmtRepo();
    if (!repo)
      return;
    let labels = [];
    try {
      const res = await fetch(
        `/api/sprints/pending-signoff?project=${encodeURIComponent(repo)}`
      );
      if (!res.ok)
        return;
      const data = await res.json();
      labels = data.labels || [];
    } catch {
      return;
    }
    for (const label of labels) {
      const card = document.getElementById(`smgmt-card-${label}`);
      if (!card)
        continue;
      card.classList.add("smgmt-pending-signoff");
      if (card.querySelector(".smgmt-pending-signoff-badge"))
        continue;
      const header = card.querySelector(".smgmt-sprint-header, .sc-header");
      if (!header)
        continue;
      const badge = document.createElement("span");
      badge.className = "smgmt-pending-signoff-badge";
      badge.textContent = "Pending sign-off";
      badge.setAttribute("title", "Awaiting sign-off before this sprint goes live");
      header.appendChild(badge);
    }
  }

  // apps/dashboard/static/src/sprint-board/history.js
  var _HIST_ACTION_STATES = /* @__PURE__ */ new Set([
    "ready_to_merge",
    "needs_rework",
    "failed",
    "partial_finished"
  ]);
  var _HIST_INBOX_STATES = _HIST_ACTION_STATES;
  var _histServerAttention = null;
  function _histServerAttentionCount() {
    return _histServerAttention;
  }
  function _histNeedsActionCount() {
    if (_histServerAttention !== null)
      return _histServerAttention;
    if ((_histLedgerData || []).some((s) => s && s.display_state))
      return _histBadgeCounts(_histLedgerData).failed;
    return (_histLedgerData || []).reduce(
      (acc, s) => acc + (_HIST_ACTION_STATES.has(s && s.lifecycle_state) ? 1 : 0),
      0
    );
  }
  var _histLedgerData = [];
  globalThis._histLedgerData = _histLedgerData;
  var _HIST_PAGE_SIZE = 20;
  var _histTotal = 0;
  var _histNextCursor = null;
  var _histHasCursor = false;
  var _histCounts = null;
  var _histLoadingMore = false;
  var _histLoadMoreFailed = false;
  var _histExpanded = /* @__PURE__ */ new Set();
  var _histFoldSize = 10;
  var _histFoldExpanded = /* @__PURE__ */ new Set();
  var _histLedgerCacheRepo = "";
  var _histGen = 0;
  var _histLedgerCacheAt = 0;
  var _HIST_LEDGER_TTL_MS = 3e5;
  var _histLedgerInflight = null;
  var _histShowClosed = true;
  var _histStatusFilter = "all";
  var _histSearchText = "";
  var _histTidyOpen = false;
  function _histResetLedgerCache() {
    _histGen += 1;
    _histLedgerData = [];
    globalThis._histLedgerData = _histLedgerData;
    _histTotal = 0;
    _histNextCursor = null;
    _histHasCursor = false;
    _histCounts = null;
    _histServerAttention = null;
    _histLoadingMore = false;
    _histLoadMoreFailed = false;
    _histLedgerCacheRepo = "";
    _histLedgerCacheAt = 0;
    _histLedgerInflight = null;
  }
  function _histIsLoading() {
    return !!_histLedgerInflight;
  }
  function _histErrorHtml() {
    return `<div class="hist-ledger-error" role="alert">
    <i class="ti ti-alert-circle" aria-hidden="true"></i>
    <span>Could not load sprint history.</span>
    <button class="hist-ledger-retry" onclick="_histForceRefresh()">
      <i class="ti ti-refresh"></i> Retry
    </button>
  </div>`;
  }
  var _histRenderRaf = 0;
  var _histStaleBySprint = {};
  var _histRunStats = {};
  function _histIsLocked(state) {
    const s = (state || "").toLowerCase();
    return s === "finished" || s === "deleted" || s === "completed";
  }
  function _histIsChild(label) {
    return /^sprint-\d+\.\d+/.test(label || "");
  }
  function _histFmtSecs(secs) {
    if (secs == null || isNaN(secs))
      return "-";
    secs = Math.round(secs);
    if (secs < 60)
      return secs + "s";
    const m = Math.floor(secs / 60), s = secs % 60;
    if (m < 60)
      return s ? `${m}m ${s}s` : `${m}m`;
    const h = Math.floor(m / 60), mm = m % 60;
    return mm ? `${h}h ${mm}m` : `${h}h`;
  }
  function _histFmtTokens(n) {
    if (n == null || isNaN(n))
      return "0";
    if (n >= 1e6)
      return (n / 1e6).toFixed(1) + "M";
    if (n >= 1e3)
      return (n / 1e3).toFixed(1) + "k";
    return String(n);
  }
  function _histIssueChip(iss, opts) {
    opts = opts || {};
    const st = (iss.state || "").toLowerCase();
    const agent = (iss.agent_status || "").toLowerCase();
    if (iss.failure_reason || agent === "failed") {
      return { cls: "crashed", label: "CRASHED \xB7 in-progress" };
    }
    if (st === "merged" || agent === "completed" || agent === "done") {
      return { cls: "merged", label: "MERGED" };
    }
    if (opts.binary) {
      return { cls: "crashed", label: "NOT DONE" };
    }
    if (st === "closed")
      return { cls: "crashed", label: "CRASHED" };
    if (iss.time_spent != null)
      return { cls: "uat", label: "OPEN \xB7 UAT" };
    return { cls: "notrun", label: "NOT RUN" };
  }
  function _histSprintShowsBinaryIssues(s) {
    if (!s)
      return false;
    if ((s.end_reason || "").toLowerCase() === "queued")
      return false;
    if (_histSprintFailed(s))
      return true;
    const st = (s.lifecycle_state || "").toLowerCase();
    return [
      "partial_finished",
      "needs_rework",
      "ready_to_merge",
      "completed",
      "failed",
      "cancelled"
    ].includes(st);
  }
  function _histIssueIcon(iss, sprint) {
    const binary = _histSprintShowsBinaryIssues(sprint);
    const chip2 = _histIssueChip(iss, { binary });
    if (chip2.cls === "merged") {
      return '<span class="iss-icon ok"><i class="ti ti-check"></i></span>';
    }
    if (chip2.cls === "crashed") {
      return '<span class="iss-icon fail"><i class="ti ti-x"></i></span>';
    }
    return '<span class="iss-icon idle"></span>';
  }
  function _histIssueSucceeded(iss, sprint) {
    return _histIssueChip(iss, { binary: _histSprintShowsBinaryIssues(sprint) }).cls === "merged";
  }
  function _histProgressText(s, group) {
    if (s && s.counts && !group) {
      const c = s.counts;
      const moved = c.moved ? ` \xB7 ${c.moved} moved` : "";
      return c.total || c.moved ? `${c.done}/${c.total} done${moved}` : "";
    }
    const issues = group ? _histIssuesForDisplay(s, group) : Array.isArray(s.issues) ? s.issues : [];
    if (!issues.length)
      return "";
    const done = issues.filter((i) => _histIssueSucceeded(i, s)).length;
    const failed = issues.filter((i) => {
      const chip2 = _histIssueChip(i, { binary: _histSprintShowsBinaryIssues(s) });
      return chip2.cls === "crashed";
    }).length;
    if (failed) {
      return `${done}/${issues.length} done \xB7 ${failed} failed`;
    }
    return `${done}/${issues.length} done`;
  }
  function _histLooseEndCount(s) {
    const r = s.reconciliation;
    if (r && Array.isArray(r.checks) && !r.all_clear) {
      const n = r.checks.filter((c) => !c.ok).length;
      if (n)
        return n;
    }
    const g = _histStaleBySprint[s.label];
    if (g && g.count)
      return g.count;
    return 0;
  }
  function _histHeadStatsHtml(s, group) {
    const parts = [];
    const progress = _histProgressText(s, group);
    if (progress)
      parts.push(progress);
    const stats = _histRunStats[s.label];
    const agentSecs = stats && stats.has_runs && stats.agent_total_seconds != null ? stats.agent_total_seconds : null;
    if (agentSecs != null) {
      parts.push(_histFmtSecs(agentSecs) + " agent");
    } else if (s.duration != null) {
      parts.push(_histFmtSecs(s.duration));
    }
    const looseN = _histLooseEndCount(s);
    if (looseN)
      parts.push(looseN + " loose end" + (looseN !== 1 ? "s" : ""));
    if (!parts.length)
      return "";
    return '<span class="hist-head-stats">' + parts.map((p) => '<span class="hist-head-stat">' + escHtml(p) + "</span>").join("") + "</span>";
  }
  function _histIssueLogUrl(s, issueNum) {
    const base = _histLogsUrl(s);
    if (issueNum == null)
      return base;
    const sep = base.includes("?") ? "&" : "?";
    return base + sep + "issue=" + encodeURIComponent(String(issueNum)) + "&view=raw";
  }
  function _histLogDrawerAttrs(s, num2, title, reason) {
    return `data-fd-log="${escHtml(String(num2))}" data-fd-sprint="${escHtml(String(s.label || ""))}" data-fd-project="${escHtml(_histRepo(s))}" data-fd-title="${escHtml(String(title))}" data-fd-reason="${escHtml(String(reason))}"`;
  }
  function _histFailedIssueMeta(ft, s) {
    const issues = Array.isArray(s.issues) ? s.issues : [];
    const hit = issues.find((i) => String(i.ticket_id) === String(ft.ticket_id));
    return {
      title: _histIssueTitle(hit || ft, s),
      time: hit && hit.time_spent != null ? hit.time_spent : null
    };
  }
  function _histFailReasonParts(ft, s) {
    const meta = _histFailedIssueMeta(ft, s);
    const reason = String(ft.failure_reason || "Agent failed");
    let title = meta.title;
    let accent = reason;
    if (title && reason.toLowerCase().startsWith(title.toLowerCase())) {
      accent = reason.slice(title.length).replace(/^[\s·—-]+/, "").trim();
    } else if (!title) {
      accent = reason;
      title = "";
    }
    return { title, accent, time: meta.time };
  }
  function _histIssueTitle(iss, s, titleMap) {
    if (iss.title)
      return String(iss.title);
    const tid = iss.ticket_id;
    if (titleMap && tid != null) {
      const hit = titleMap.get(tid) || titleMap.get(String(tid));
      if (hit)
        return String(hit);
    }
    try {
      const tickets = s && s.label && _smgmtBySprint[s.label] || [];
      const hit = tickets.find((t) => String(t.number) === String(tid));
      if (hit && hit.title)
        return String(hit.title);
    } catch (_) {
    }
    try {
      for (const row of _histLedgerData || []) {
        const hit = (row.issues || []).find(
          (i) => String(i.ticket_id) === String(tid) && i.title
        );
        if (hit)
          return String(hit.title);
      }
    } catch (_) {
    }
    return "";
  }
  function _histBuildLineageTitleMap(group) {
    const map = /* @__PURE__ */ new Map();
    if (!group)
      return map;
    for (const s of _histGroupMembers(group)) {
      for (const iss of s.issues || []) {
        if (iss.ticket_id != null && iss.title) {
          map.set(iss.ticket_id, String(iss.title));
        }
      }
      try {
        const tickets = s.label && _smgmtBySprint[s.label] || [];
        for (const t of tickets) {
          if (t.number != null && t.title && !map.has(t.number)) {
            map.set(t.number, String(t.title));
          }
        }
      } catch (_) {
      }
    }
    return map;
  }
  function _histCanonicalOwnerLabel(ticketId, group) {
    if (!group || ticketId == null)
      return null;
    let bestSub = -1;
    let owner = null;
    for (const s of _histGroupMembers(group)) {
      const sub = _histLabelParts(s.label).sub;
      const listed = (s.issues || []).some(
        (i) => String(i.ticket_id) === String(ticketId)
      );
      if (listed && sub >= bestSub) {
        bestSub = sub;
        owner = s.label;
      }
    }
    return owner;
  }
  function _histIssuesForDisplay(s, group) {
    const issues = Array.isArray(s.issues) ? s.issues : [];
    if (!group)
      return issues;
    return issues.filter((iss) => {
      if (iss.ticket_id == null)
        return true;
      const owner = _histCanonicalOwnerLabel(iss.ticket_id, group);
      return owner === s.label;
    });
  }
  function _histSprintFailed(s) {
    const st = (s.lifecycle_state || "").toLowerCase();
    if (st === "failed")
      return true;
    if (st !== "needs_rework")
      return false;
    const er = (s.end_reason || "").toLowerCase();
    if (er === "natural" || er === "merge_sprint")
      return false;
    if (er === "queued")
      return false;
    const failed = Array.isArray(s.failed_tickets) ? s.failed_tickets : [];
    if (failed.length)
      return true;
    const issues = Array.isArray(s.issues) ? s.issues : [];
    if (issues.length && issues.every(
      (i) => (i.state || "").toLowerCase() === "merged" || (i.agent_status || "").toLowerCase() === "completed"
    ))
      return false;
    return true;
  }
  function _histFdAttrs(num2, s, title, reason) {
    return `data-fd-issue="${escHtml(String(num2))}" data-fd-sprint="${escHtml(String(s.label || ""))}" data-fd-project="${escHtml(_histRepo(s))}" data-fd-title="${escHtml(String(title || ""))}" data-fd-reason="${escHtml(String(reason || ""))}"`;
  }
  function _histFailedInlineHtml(s) {
    const failed = Array.isArray(s && s.failed_tickets) ? s.failed_tickets : [];
    if (!failed.length)
      return "";
    const items = failed.map((ft) => {
      const id = ft.ticket_id != null ? "#" + ft.ticket_id : "#?";
      const title = _histFailedIssueMeta(ft, s).title;
      const dest = ft.moved_to || ft.destination || "backlog";
      const fd = ft.ticket_id != null && _histRepo(s) ? " " + _histFdAttrs(ft.ticket_id, s, title, ft.failure_reason) + ' role="button" tabindex="0"' : "";
      return `<span class="hist-failed-ticket" data-ref="history.failed-ticket"${fd}><span class="fail-id">${escHtml(String(id))}</span> <span class="hist-failed-title">${escHtml(title)}</span> \u2192 ${escHtml(String(dest))}</span>`;
    }).join(", ");
    return `<p class="hist-failed-inline hist-notdone">${failed.length} not done: ${items}</p>`;
  }
  function _histPartialChildrenHtml(s) {
    const state = (s.lifecycle_state || "").toLowerCase();
    if (state !== "partial_finished")
      return "";
    const children = Array.isArray(s.partial_children) ? s.partial_children : [];
    if (!children.length)
      return "";
    const links = children.map((c) => {
      const lbl = escHtml(c);
      const display = typeof sprintLabelDisplay === "function" ? sprintLabelDisplay(c) : c;
      return `<button type="button" class="hist-partial-link" onclick="event.stopPropagation();_histFocusLabel('${lbl}')">${escHtml(display)}</button>`;
    }).join("");
    return `<div class="hist-partial-block">
    <i class="ti ti-arrows-split"></i>
    <span>Tickets moved to child sprint${children.length !== 1 ? "s" : ""}: ${links}</span>
  </div>`;
  }
  function _histFocusLabel(label) {
    if (!label)
      return;
    _histExpanded.add(label);
    _histRenderLedger(_histLedgerData);
    const el = document.querySelector(
      `.hist-card[data-label="${CSS.escape(label)}"]`
    );
    if (el)
      el.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
  function _histRepo(s) {
    const cached = _cachedFullRepo[_slug];
    if (cached)
      return cached;
    const p = s && s.project ? String(s.project) : "";
    return p.includes("/") ? p : "";
  }
  function _histPrUrl(s) {
    if (s.pr_number == null)
      return "";
    const repo = _histRepo(s);
    if (!repo)
      return "";
    return `https://github.com/${repo}/pull/${s.pr_number}`;
  }
  function _histSummaryIssueUrl(s) {
    if (s.summary_issue_url)
      return s.summary_issue_url;
    if (s.summary_issue_num == null)
      return "";
    const repo = _histRepo(s);
    if (!repo)
      return "";
    return `https://github.com/${repo}/issues/${s.summary_issue_num}`;
  }
  function _histSummaryUrl(s) {
    return _histSummaryIssueUrl(s);
  }
  function _histLogsUrl(s) {
    return `/project/${encodeURIComponent(_slug)}/logs?sprint=${encodeURIComponent(s.label || "")}`;
  }
  function _histLinksHtml(s) {
    let html = "";
    const pr = _histPrUrl(s);
    if (pr) {
      html += `<a class="hist-link link-pr" href="${escHtml(pr)}" target="_blank" rel="noopener">
               <i class="ti ti-git-pull-request"></i> PR #${s.pr_number}</a>`;
    }
    const sum = _histSummaryUrl(s);
    if (sum) {
      const sumLabel = s.summary_issue_num ? `#${s.summary_issue_num} Summary` : "Summary";
      html += `<a class="hist-link link-sum" href="${escHtml(sum)}" target="_blank" rel="noopener">
               <i class="ti ti-file-description"></i> ${escHtml(sumLabel)}</a>`;
    }
    html += `<a class="hist-link link-logs" href="${escHtml(_histLogsUrl(s))}">
             <i class="ti ti-list-details"></i> Logs</a>`;
    return `<div class="hist-links">${html}</div>`;
  }
  var _HIST_DISPLAY_CHIPS = {
    running: ["running", "RUNNING"],
    needs_signoff: ["needs_signoff", "NEEDS SIGN-OFF"],
    ready_to_merge: ["ready_to_merge", "READY TO MERGE"],
    failed: ["failed", "FAILED"],
    partial: ["partial", "PARTIAL"],
    completed: ["completed", "COMPLETED"],
    deleted: ["deleted", "DELETED"]
  };
  function _histStateChip(state, sprint) {
    const ds = sprint && sprint.display_state;
    if (ds && _HIST_DISPLAY_CHIPS[ds]) {
      const pair2 = _HIST_DISPLAY_CHIPS[ds];
      const note = sprint.display_note ? ` title="${escHtml(String(sprint.display_note))}"` : "";
      return `<span class="hist-state ${pair2[0]}"${note}>${pair2[1]}</span>`;
    }
    const s = (state || "unknown").toLowerCase();
    const er = sprint && sprint.end_reason ? String(sprint.end_reason).toLowerCase() : "";
    const displayState = s === "needs_rework" && (er === "natural" || er === "merge_sprint") && sprint && !_histSprintFailed(sprint) ? "ready_to_merge" : s === "needs_rework" && er === "queued" ? "queued_rerun" : s;
    const map = {
      completed: ["completed", "COMPLETED"],
      ready_to_merge: ["ready_to_merge", "READY TO MERGE"],
      queued_rerun: ["planning", "QUEUED \xB7 RE-RUN"],
      needs_rework: ["failed", "FAILED"],
      partial_finished: ["partial", "PARTIAL"],
      deleted: ["deleted", "DELETED"],
      running: ["running", "RUNNING"],
      draft: ["planning", "DRAFT"],
      planned: ["planning", "PLANNED"],
      finished: ["finished", "FINISHED"],
      failed: ["failed", "FAILED"],
      cancelled: ["failed", "FAILED"],
      planning: ["planning", "DRAFT"]
    };
    const pair = map[displayState] || ["unknown", displayState];
    const reason = sprint && sprint.end_reason && _histSprintFailed(sprint) ? `<span class="hist-state-reason" title="${escHtml(String(sprint.end_reason))}">${escHtml(String(sprint.end_reason))}</span>` : "";
    return `<span class="hist-state ${pair[0]}">${pair[1]}</span>${reason}`;
  }
  function _histStatChip(icon, label, value, cls) {
    const prefix = label ? escHtml(label) + " " : "";
    return `<span class="stat-chip${cls ? " " + cls : ""}">
    <i class="ti ${icon}"></i>${prefix}<b>${escHtml(value)}</b></span>`;
  }
  function _histSplitBarHtml(stats) {
    const split = Array.isArray(stats.split) ? stats.split : [];
    if (!split.length)
      return "";
    const segs = split.map(
      (seg) => `<span class="split-seg split-seg--${escHtml(seg.agent)}" style="width:${seg.pct}%"
       title="${escHtml(seg.agent)} \xB7 ${seg.pct}% (${escHtml(_histFmtSecs(seg.seconds))})">${seg.pct}%</span>`
    ).join("");
    const legend = split.map(
      (seg) => `<span class="split-legend-item"><span class="split-swatch split-swatch--${escHtml(seg.agent)}"></span>
       ${escHtml(seg.agent)} ${seg.pct}%</span>`
    ).join("");
    return `<div class="stats-block">
    <div class="stats-section-label">Agent time split</div>
    <div class="split-bar">${segs}</div>
    <div class="split-legend">${legend}</div>
  </div>`;
  }
  function _histMergeGanttTickets(s, stats) {
    const byNum = /* @__PURE__ */ new Map();
    (Array.isArray(stats && stats.tickets) ? stats.tickets : []).forEach((t) => {
      byNum.set(String(t.ticket), t);
    });
    (Array.isArray(s.issues) ? s.issues : []).forEach((i) => {
      const id = i.ticket_id;
      if (id == null)
        return;
      const key = String(id);
      if (!byNum.has(key)) {
        byNum.set(key, { ticket: id, start: 0, end: 0, segments: [] });
      }
    });
    return Array.from(byNum.values()).sort((a, b) => {
      const sa = a.start ?? 0;
      const sb = b.start ?? 0;
      if (sa !== sb)
        return sa - sb;
      return Number(a.ticket) - Number(b.ticket);
    });
  }
  function _histStatsHtml(s) {
    const stats = _histRunStats[s.label];
    const hasRuns = !!(stats && stats.has_runs);
    const wall = hasRuns && stats.wall_seconds != null ? stats.wall_seconds : s.duration;
    const tokens = hasRuns && stats.total_tokens != null ? stats.total_tokens : s.tokens;
    const sprintFailed = _histSprintFailed(s);
    const chips = [];
    if (wall != null)
      chips.push(_histStatChip("ti-clock", "wall", _histFmtSecs(wall)));
    if (hasRuns) {
      chips.push(
        _histStatChip(
          "ti-robot",
          "agent time",
          _histFmtSecs(stats.agent_total_seconds)
        )
      );
    }
    if (tokens != null) {
      let tokVal = _histFmtTokens(tokens);
      if (hasRuns && stats.token_cost_usd != null)
        tokVal += " \u2248 $" + Number(stats.token_cost_usd).toFixed(2);
      else
        tokVal += " tok";
      chips.push(_histStatChip("ti-coin", "tokens", tokVal));
    }
    if (hasRuns) {
      if (stats.fix_round_count > 0) {
        const refs = (stats.fix_round_tickets || []).map((n) => "#" + n).join(", ");
        const word = stats.fix_round_count === 1 ? "fix round" : "fix rounds";
        chips.push(
          _histStatChip(
            "ti-refresh",
            "",
            stats.fix_round_count + " " + word + (refs ? " (" + refs + ")" : ""),
            "stat-chip--fix"
          )
        );
      }
      if (stats.slowest_ticket) {
        chips.push(
          _histStatChip(
            "ti-hourglass-low",
            "slowest",
            "#" + stats.slowest_ticket.ticket + " \xB7 " + _histFmtSecs(stats.slowest_ticket.seconds)
          )
        );
      }
      if (stats.parallel_saved_seconds != null) {
        chips.push(
          _histStatChip(
            "ti-arrows-split",
            "parallel saved",
            "~" + _histFmtSecs(stats.parallel_saved_seconds)
          )
        );
      }
      if (stats.coder_backend_split && stats.coder_backend_split.cline_count > 0) {
        const bs = stats.coder_backend_split;
        const parts = [];
        if (bs.cline_count > 0)
          parts.push(
            "cline: " + bs.cline_count + " \xB7 " + _histFmtSecs(bs.cline_seconds)
          );
        if (bs.claude_code_count > 0)
          parts.push(
            "claude-code: " + bs.claude_code_count + " \xB7 " + _histFmtSecs(bs.claude_code_seconds)
          );
        if (parts.length)
          chips.push(_histStatChip("ti-server", "backend", parts.join(" | ")));
      }
      if (sprintFailed && stats.crash) {
        const failed = (Array.isArray(s.failed_tickets) ? s.failed_tickets : []).find((ft) => ft.ticket_id === stats.crash.ticket);
        const reason = failed ? String(failed.failure_reason || "") : "";
        const crashAgent = /tester/i.test(reason) ? "tester" : "coder";
        const tail = reason ? " \xB7 " + reason.split("\n")[0].slice(0, 40) : "";
        chips.push(
          _histStatChip(
            "ti-alert-triangle",
            "crash",
            "#" + stats.crash.ticket + " \xB7 " + crashAgent + tail,
            "stat-chip--crash"
          )
        );
      }
    }
    const splitHtml = hasRuns ? _histSplitBarHtml(stats) : "";
    return `<div class="stats" data-stats-label="${escHtml(s.label || "")}">
    <div class="stat-chips">${chips.join("")}</div>
    ${splitHtml}
  </div>`;
  }
  function _histSeedRunStatsFromInline(sprints) {
    if (!Array.isArray(sprints))
      return;
    for (const s of sprints) {
      if (s && s.label && s.run_stats != null && !(s.label in _histRunStats)) {
        _histRunStats[s.label] = s.run_stats;
      }
    }
  }
  async function _histLoadRunStats(label) {
    if (label in _histRunStats)
      return;
    const repo = _cachedFullRepo[_slug];
    try {
      const url = "/api/sprints/" + encodeURIComponent(label) + "/run-stats" + (repo ? "?project=" + encodeURIComponent(repo) : "");
      const resp = await fetch(url);
      if (!resp.ok)
        return;
      _histRunStats[label] = await resp.json();
      _histScheduleLedgerRender();
    } catch (_) {
    }
  }
  function _histScheduleLedgerRender() {
    if (_histRenderRaf)
      return;
    _histRenderRaf = requestAnimationFrame(() => {
      _histRenderRaf = 0;
      _histRenderLedger(_histLedgerData);
    });
  }
  function _histShowLedgerSkeleton() {
    const el = document.getElementById("hist-ledger");
    if (!el || _histLedgerData && _histLedgerData.length)
      return;
    el.innerHTML = `<div class="hist-ledger-skeleton" aria-busy="true" aria-label="Loading sprint history">
    <div class="hist-skeleton-card"></div>
    <div class="hist-skeleton-card"></div>
    <div class="hist-skeleton-card"></div>
  </div>`;
  }
  function _histReconcileLabel(name) {
    return {
      summary_issue: "Summary issue",
      sprint_pr: "Sprint PR",
      stale_labels: "Status labels"
    }[name] || name;
  }
  function _histIssueUrl(num2) {
    if (num2 == null)
      return "";
    const repo = _cachedFullRepo[_slug] || "";
    if (!repo)
      return "";
    return `https://github.com/${repo}/issues/${num2}`;
  }
  function _histPostSprintHtml(s) {
    const ps = s.post_sprint;
    if (!ps)
      return "";
    const doc = ps.documenter;
    const rev = ps.reviewer;
    const docRan = doc && doc.status && doc.status !== "skipped";
    const revRan = rev && rev.status && rev.status !== "skipped";
    if (!docRan && !revRan)
      return "";
    let rows = "";
    if (doc) {
      let body = "";
      if (doc.status === "skipped") {
        body = '<span class="ps-skipped">Skipped: nothing merged</span>';
      } else if (doc.status === "failed") {
        body = '<span class="ps-skipped">Documenter failed</span>';
      } else if ((doc.files_touched || []).length) {
        body = (doc.files_touched || []).map((f) => `<code class="ps-file">${escHtml(String(f))}</code>`).join("");
        if (doc.commit_sha) {
          body += `<div class="ps-meta">Commit ${escHtml(String(doc.commit_sha).slice(0, 8))}</div>`;
        }
      } else if (doc.status === "succeeded") {
        body = '<span class="ps-skipped">No doc files changed</span>';
      }
      if (body) {
        rows += `<div class="ps-row"><span class="ps-label">Documenter</span><span class="ps-body">${body}</span></div>`;
      }
    }
    if (rev) {
      let body = "";
      if (rev.status === "skipped") {
        body = '<span class="ps-skipped">Skipped</span>';
      } else if (rev.status === "failed") {
        body = '<span class="ps-skipped">Reviewer failed</span>';
      } else {
        const tickets = rev.follow_up_tickets || [];
        if (tickets.length) {
          body = tickets.map((n) => {
            const url = _histIssueUrl(n);
            const inner = `#${n}`;
            return url ? `<a class="ps-ticket" href="${escHtml(url)}" target="_blank" rel="noopener">${escHtml(inner)}</a>` : `<span class="ps-ticket">${escHtml(inner)}</span>`;
          }).join("");
        } else {
          body = '<span class="ps-skipped">No follow-up tickets opened</span>';
        }
        const counts = [];
        if (rev.blockers)
          counts.push(
            rev.blockers + " blocker" + (rev.blockers !== 1 ? "s" : "")
          );
        if (rev.suggestions)
          counts.push(
            rev.suggestions + " suggestion" + (rev.suggestions !== 1 ? "s" : "")
          );
        if (rev.nits)
          counts.push(rev.nits + " nit" + (rev.nits !== 1 ? "s" : ""));
        if (counts.length)
          body += `<div class="ps-meta">${escHtml(counts.join(" \xB7 "))}</div>`;
        if (rev.comment_url) {
          body += `<div class="ps-meta"><a href="${escHtml(rev.comment_url)}" target="_blank" rel="noopener">Review comment \u2197</a></div>`;
        }
      }
      if (body) {
        rows += `<div class="ps-row"><span class="ps-label">Reviewer</span><span class="ps-body">${body}</span></div>`;
      }
    }
    if (!rows)
      return "";
    const note = ps.note || "Agents ran after ticket work finished";
    return `<div class="hist-post-sprint">
    <div class="ps-head"><i class="ti ti-clock-play"></i> ${escHtml(note)}</div>
    ${rows}
  </div>`;
  }
  function _histReconcileHtml(s) {
    const r = s.reconciliation;
    if (!r || !Array.isArray(r.checks) || !r.checks.length)
      return "";
    const allClear = !!r.all_clear;
    const items = r.checks.map((c) => {
      const ok = !!c.ok;
      const icon = ok ? "ti-circle-check" : "ti-alert-triangle";
      const detail = c.detail || (ok ? "OK" : "unresolved");
      return `<div class="recon-item ${ok ? "ok" : "fail"}">
      <i class="ti ${icon}"></i>
      <span><span class="recon-label">${escHtml(_histReconcileLabel(c.name))}:</span>
        <span class="recon-detail">${escHtml(detail)}</span></span>
    </div>`;
    }).join("");
    const failed = r.checks.filter((c) => !c.ok).length;
    const summary = allClear ? "All clear: no loose ends" : failed + (failed === 1 ? " item unresolved" : " items unresolved");
    return `<div class="recon">
    <div class="recon-head ${allClear ? "clear" : "flagged"}">
      <i class="ti ${allClear ? "ti-checks" : "ti-alert-triangle"}"></i>
      Reconciliation <span class="recon-summary">\xB7 ${escHtml(summary)}</span>
    </div>
    ${items}
  </div>`;
  }
  function _histLegendHtml() {
    return `<div class="hist-legend-top" aria-label="Agent colours">
    <span class="hist-legend-label">Agents</span>
    <span class="hist-legend-item"><span class="hist-swatch hist-swatch--coder"></span> coder</span>
    <span class="hist-legend-item"><span class="hist-swatch hist-swatch--tester"></span> tester</span>
    <span class="hist-legend-item"><span class="hist-swatch hist-swatch--documenter"></span> documenter</span>
    <span class="hist-legend-item"><span class="hist-swatch hist-swatch--reviewer"></span> reviewer</span>
    <span class="hist-legend-item"><span class="hist-swatch hist-swatch--fix"></span> fix round</span>
  </div>`;
  }
  function _histFixRoundSeconds(stats) {
    if (!stats)
      return 0;
    if (stats.fix_round_seconds != null)
      return Math.max(0, Number(stats.fix_round_seconds) || 0);
    let total = 0;
    for (const t of stats.tickets || []) {
      for (const seg of t.segments || []) {
        if (seg.fix_round)
          total += seg.duration || 0;
      }
    }
    return total;
  }
  function _histAgentSeconds(stats) {
    const raw = stats && stats.agent_seconds || {};
    return {
      coder: raw.coder || 0,
      tester: raw.tester || 0,
      documenter: raw.documenter || 0,
      reviewer: raw.reviewer || 0
    };
  }
  function _histAgentBarSegments(stats) {
    if (!stats || !stats.has_runs)
      return [];
    const fixSecs = _histFixRoundSeconds(stats);
    const a = _histAgentSeconds(stats);
    const coderNet = Math.max(0, a.coder - fixSecs);
    const parts = [
      { key: "coder", seconds: coderNet, cls: "hist-bar-coder" },
      { key: "fix", seconds: fixSecs, cls: "hist-bar-fix" },
      { key: "tester", seconds: a.tester, cls: "hist-bar-tester" },
      { key: "documenter", seconds: a.documenter, cls: "hist-bar-documenter" },
      { key: "reviewer", seconds: a.reviewer, cls: "hist-bar-reviewer" }
    ].filter((p) => p.seconds > 0);
    const total = parts.reduce((n, p) => n + p.seconds, 0) || 1;
    return parts.map((p) => ({
      ...p,
      pct: Math.max(0.5, p.seconds / total * 100),
      label: _histFmtSecs(p.seconds)
    }));
  }
  function _histMetricsElapsedLabel(s, stats) {
    const hasRuns = !!(stats && stats.has_runs);
    const secs = hasRuns && stats.agent_total_seconds != null ? stats.agent_total_seconds : s.duration;
    if (secs == null)
      return "";
    return `${escHtml(_histFmtSecs(secs))} <small>elapsed</small>`;
  }
  function _histAgentTimeBarHtml(stats) {
    const segs = _histAgentBarSegments(stats);
    if (!segs.length) {
      return `<div class="hist-agent-bar hist-agent-bar--empty" aria-hidden="true"></div>`;
    }
    const inner = segs.map((seg) => {
      const showLabel = seg.key !== "fix" && seg.pct >= 8;
      return `<span class="hist-agent-bar-seg ${seg.cls}" style="width:${seg.pct}%" title="${escHtml(seg.label)}">${showLabel ? escHtml(seg.label) : ""}</span>`;
    }).join("");
    return `<div class="hist-agent-bar">${inner}</div>`;
  }
  function _histAgentBreakdownHtml(stats) {
    if (!stats || !stats.has_runs)
      return "";
    const fixSecs = _histFixRoundSeconds(stats);
    const a = _histAgentSeconds(stats);
    const coderNet = Math.max(0, a.coder - fixSecs);
    const rows = [
      { cls: "hist-swatch--coder", label: "coder", secs: coderNet },
      { cls: "hist-swatch--fix", label: "fix round", secs: fixSecs },
      { cls: "hist-swatch--tester", label: "tester", secs: a.tester },
      { cls: "hist-swatch--documenter", label: "documenter", secs: a.documenter },
      { cls: "hist-swatch--reviewer", label: "reviewer", secs: a.reviewer }
    ].filter((r) => r.secs > 0);
    if (!rows.length)
      return "";
    return `<div class="hist-agent-breakdown">${rows.map(
      (r) => `<span class="hist-agent-at"><span class="hist-swatch ${r.cls}"></span>${escHtml(r.label)} <b>${escHtml(_histFmtSecs(r.secs))}</b></span>`
    ).join("")}</div>`;
  }
  function _histMetricsChipsHtml(s, stats) {
    const hasRuns = !!(stats && stats.has_runs);
    const wall = hasRuns && stats.wall_seconds != null ? stats.wall_seconds : s.duration;
    const tokens = hasRuns && stats.total_tokens != null ? stats.total_tokens : s.tokens;
    const chips = [];
    if (wall != null)
      chips.push(
        `<span class="hist-metric-chip">wall ${_histFmtSecs(wall)}</span>`
      );
    if (hasRuns) {
      chips.push(
        `<span class="hist-metric-chip">agent time ${_histFmtSecs(stats.agent_total_seconds)}</span>`
      );
    }
    if (tokens != null) {
      chips.push(
        `<span class="hist-metric-chip">tokens ${_histFmtTokens(tokens)}</span>`
      );
    }
    if (hasRuns && stats.fix_round_count > 0) {
      const refs = (stats.fix_round_tickets || []).map((n) => "#" + n).join(", ");
      chips.push(
        `<span class="hist-metric-chip hist-metric-chip--warn">${stats.fix_round_count} fix round` + (refs ? ` (${escHtml(refs)})` : "") + `</span>`
      );
    }
    if (hasRuns && stats.slowest_ticket) {
      chips.push(
        `<span class="hist-metric-chip">slowest #${stats.slowest_ticket.ticket} \xB7 ${_histFmtSecs(stats.slowest_ticket.seconds)}</span>`
      );
    }
    if (hasRuns && stats.parallel_saved_seconds != null) {
      chips.push(
        `<span class="hist-metric-chip">parallel saved ~${_histFmtSecs(stats.parallel_saved_seconds)}</span>`
      );
    }
    return chips.length ? `<div class="hist-metric-chips">${chips.join("")}</div>` : "";
  }
  function _histTimelineRowsHtml(s, stats) {
    const tickets = _histMergeGanttTickets(s, stats);
    if (!tickets.length)
      return "";
    const scale = Math.max(1, stats.wall_seconds || 0);
    const rows = tickets.map((t) => {
      const dur = Math.max(0, (t.end || 0) - (t.start || 0));
      const fixN = (t.segments || []).filter((seg) => seg.fix_round).length;
      let durLabel = _histFmtSecs(
        dur || t.segments?.reduce((n, seg) => n + (seg.duration || 0), 0)
      );
      if (fixN)
        durLabel += " \xB7 fix";
      const segs = (t.segments || []).map((seg) => {
        const left = seg.start / scale * 100;
        const width = Math.max(0.5, seg.duration / scale * 100);
        const agentCls = seg.agent === "tester" ? "hist-tl-tester" : "hist-tl-coder";
        const cls = "hist-tl-seg " + agentCls;
        const title = `${seg.agent}${seg.fix_round ? " (fix round)" : ""} \xB7 ${_histFmtSecs(seg.duration)}`;
        return `<span class="${cls}" style="left:${left}%;width:${width}%" title="${escHtml(title)}"></span>`;
      }).join("");
      return `<div class="hist-tl-row">
      <span class="hist-tl-num">#${escHtml(String(t.ticket))}</span>
      <div class="hist-tl-track">${segs}</div>
      <span class="hist-tl-dur">${escHtml(durLabel)}</span>
    </div>`;
    }).join("");
    return `<div class="hist-tl-section"><div class="hist-sec-label">Timeline</div>${rows}</div>`;
  }
  function _histFixCountForIssue(issueNum, stats) {
    if (!stats || !stats.tickets)
      return 0;
    const hit = stats.tickets.find((t) => String(t.ticket) === String(issueNum));
    if (!hit)
      return 0;
    return (hit.segments || []).filter((seg) => seg.fix_round).length;
  }
  function _histDoneIssueRowHtml(iss, s, stats, titleMap) {
    const num2 = iss.ticket_id;
    const id = num2 != null ? "#" + num2 : "#?";
    const titleText = _histIssueTitle(iss, s, titleMap);
    const repo = _histRepo(s);
    const chip2 = _histIssueChip(iss, { binary: _histSprintShowsBinaryIssues(s) });
    const crashed = chip2.cls === "crashed";
    const clickable = num2 != null && repo ? ` role="link" tabindex="0" onclick="event.stopPropagation();window.open('https://github.com/${escHtml(repo)}/issues/${escHtml(String(num2))}','_blank','noopener')"` : "";
    const icon = _histIssueIcon(iss, s);
    let dur = _histFmtSecs(iss.time_spent);
    const fixN = _histFixCountForIssue(num2, stats);
    if (fixN)
      dur += ` \xB7 ${fixN} fix`;
    const reason = crashed && iss.failure_reason ? `<span class="hist-irow-reason">${escHtml(String(iss.failure_reason))}</span>` : "";
    const logHtml = crashed && num2 != null ? `<a class="hist-irow-log" href="${escHtml(_histIssueLogUrl(s, num2))}" ${_histLogDrawerAttrs(s, num2, titleText, iss.failure_reason || "")} onclick="event.stopPropagation()" title="View issue log">Log \u2192</a>` : "";
    return `<div class="hist-irow${crashed ? " hist-irow--failed" : ""}${clickable ? " hist-irow-link" : ""}"${clickable}>
    ${icon}
    <span class="hist-irow-main">
      <span class="hist-irow-line">
        <span class="hist-irow-num">${escHtml(String(id))}</span>
        <span class="hist-irow-title">${escHtml(titleText)}</span>
      </span>
      ${reason}
    </span>
    <span class="hist-irow-dur">${escHtml(dur)}</span>
    ${logHtml}
  </div>`;
  }
  function _histDoneIssuesHtml(s, group) {
    const titleMap = group ? _histBuildLineageTitleMap(group) : /* @__PURE__ */ new Map();
    const issues = group ? _histIssuesForDisplay(s, group) : Array.isArray(s.issues) ? s.issues : [];
    if (!issues.length)
      return "";
    const stats = _histRunStats[s.label];
    return `<div class="hist-issue-rows">${issues.map((i) => _histDoneIssueRowHtml(i, s, stats, titleMap)).join("")}</div>`;
  }
  function _histCardShowsDoneSummary(s, group) {
    const issues = group ? _histIssuesForDisplay(s, group) : Array.isArray(s.issues) ? s.issues : [];
    if (_histSprintFailed(s))
      return issues.length > 0;
    if (issues.length)
      return true;
    const state = (s.lifecycle_state || "").toLowerCase();
    return state === "ready_to_merge" || state === "completed" || state === "running";
  }
  function _histCardOutcomeHtml(s, group) {
    const issues = group ? _histIssuesForDisplay(s, group) : Array.isArray(s.issues) ? s.issues : [];
    if (!_histCardShowsDoneSummary(s, group) && !issues.length)
      return "";
    return `${_histChildMetricsHtml(s)}${_histDoneIssuesHtml(s, group)}`;
  }
  var _histAgentTimeExpanded = /* @__PURE__ */ new Set();
  var _histMetricsDetailsExpanded = /* @__PURE__ */ new Set();
  function _histChildMetricsHtml(s) {
    const stats = _histRunStats[s.label];
    const metricsOpen = _histAgentTimeExpanded.has(s.label);
    const lbl = escHtml(s.label || "");
    const chev = metricsOpen ? "ti-chevron-down" : "ti-chevron-right";
    const barHtml = stats && stats.has_runs ? _histAgentTimeBarHtml(stats) : "";
    const elapsed = _histMetricsElapsedLabel(s, stats);
    const elapsedHtml = elapsed ? `<span class="hist-metrics-elapsed">${elapsed}</span>` : "";
    const body = metricsOpen ? `<div class="hist-metrics-body">
        ${_histAgentBreakdownHtml(stats)}
        ${_histMetricsChipsHtml(s, stats)}
        ${_histTimelineRowsHtml(s, stats)}
        ${_histPostSprintHtml(s)}
        ${_histReconcileHtml(s)}
      </div>` : "";
    return `<div class="hist-metrics-v2${metricsOpen ? " open" : ""}">
    <div class="hist-metrics-head" role="button" tabindex="0" aria-expanded="${metricsOpen}" onclick="event.stopPropagation();_histToggleAgentTime('${lbl}')"
         onkeydown="if(event.target===this&&(event.key==='Enter'||event.key===' ')){event.preventDefault();event.stopPropagation();_histToggleAgentTime('${lbl}');}">
      <i class="ti ${chev} hist-chev"></i>
      <span class="hist-metrics-label">Agent time</span>
      ${barHtml}
      ${elapsedHtml}
    </div>
    ${body}
  </div>`;
  }
  function _histParentFromLabel(label) {
    const { base, sub } = _histLabelParts(label);
    if (!sub)
      return "";
    const display = sprintLabelDisplay(base).replace("Sprint ", "");
    return `\u2190 from ${display}`;
  }
  function _histChildCardHtml(s, group, opts) {
    opts = opts || {};
    const isLineageParent = !!opts.isLineageParent;
    const expanded = _histExpanded.has(s.label);
    const lbl = escHtml(s.label || "");
    const state = (s.lifecycle_state || "").toLowerCase();
    const displayState = state === "needs_rework" && s.end_reason && (String(s.end_reason).toLowerCase() === "natural" || String(s.end_reason).toLowerCase() === "merge_sprint") && !_histSprintFailed(s) ? "ready_to_merge" : state;
    const cls = ["hist-child-card"];
    if (isLineageParent)
      cls.push("hist-lineage-parent");
    if (displayState === "ready_to_merge")
      cls.push("ready");
    if (displayState === "completed")
      cls.push("settled");
    if (expanded)
      cls.push("expanded");
    const fromLine = !isLineageParent && _histIsChild(s.label) ? _histParentFromLabel(s.label) : "";
    if (expanded && !(s.label in _histRunStats))
      _histLoadRunStats(s.label);
    const body = expanded ? `<div class="hist-child-body">
        ${isLineageParent ? _histPartialChildrenHtml(s) : ""}
        ${_histWhatListHtml(s, group)}
        ${_histCardOutcomeHtml(s, group)}
      </div>` : "";
    return `<div class="${cls.join(" ")}" data-label="${lbl}" data-ref="${opts.dataRef || "history.child-sprint"}">
    ${_histRowHtml(s, group, { bulkCompleteBtn: opts.bulkCompleteBtn, child: true, fromLine })}
    ${_histFailedInlineHtml(s)}
    ${body}
    ${opts.nestedHtml || ""}
  </div>`;
  }
  function _histWhatListHtml(s, group) {
    if (_histIsLocked(s.lifecycle_state))
      return "";
    const state = (s.lifecycle_state || "").toLowerCase();
    const displayIssues = group ? _histIssuesForDisplay(s, group) : Array.isArray(s.issues) ? s.issues : [];
    if (_histSprintFailed(s)) {
      const failed = Array.isArray(s.failed_tickets) ? s.failed_tickets : [];
      const issues = displayIssues;
      const sprintReason = s.failure_reason || s.end_reason;
      if (!failed.length && !sprintReason)
        return "";
      const n = failed.length || 1;
      if (issues.length) {
        return `<div class="hist-what-list">
        <div class="hist-what-head hist-what-head--failed">Why it failed \xB7 ${n} issue${n !== 1 ? "s" : ""} crashed</div>
      </div>`;
      }
      const items = failed.map((ft) => {
        const id = ft.ticket_id != null ? "#" + ft.ticket_id : "#?";
        const parts = _histFailReasonParts(ft, s);
        const titleHtml = parts.title ? `<span class="wl-title">${escHtml(parts.title)}</span>` : "";
        const accentHtml = parts.accent ? `<span class="wl-reason-accent">${escHtml(parts.accent)}</span>` : "";
        const timeHtml = parts.time != null ? `<span class="wl-time">${escHtml(_histFmtSecs(parts.time))}</span>` : "";
        const logHref = escHtml(_histIssueLogUrl(s, ft.ticket_id));
        return `<div class="wl-item">
        <span class="wl-icon fail"><i class="ti ti-x"></i></span>
        <span class="wl-main">
          <span class="wl-id">${escHtml(String(id))}</span>
          ${titleHtml}${accentHtml}
        </span>
        ${timeHtml}
        <a class="wl-log" href="${logHref}" ${_histLogDrawerAttrs(s, ft.ticket_id, "", "")} onclick="event.stopPropagation()" title="View issue log">Log \u2192</a>
      </div>`;
      }).join("");
      const summary = !failed.length && sprintReason ? `<div class="wl-item"><span class="wl-reason-accent">${escHtml(String(sprintReason))}</span></div>` : "";
      return `<div class="hist-what-list">
      <div class="hist-what-head hist-what-head--failed">Why it failed \xB7 ${n} issue${n !== 1 ? "s" : ""} crashed</div>
      ${items}${summary}
    </div>`;
    }
    if (state === "partial_finished" || state === "needs_rework") {
      const unfinished = displayIssues.filter(
        (i) => (i.state || "").toLowerCase() !== "merged"
      );
      if (!unfinished.length)
        return "";
      const n = unfinished.length;
      const m = displayIssues.length;
      return `<div class="hist-what-list">
      <div class="hist-what-head">Unfinished ${n} of ${m}</div>
    </div>`;
    }
    return "";
  }
  function _histReconPassedHtml(s) {
    const r = s.reconciliation;
    if (!r || !Array.isArray(r.checks) || !r.checks.length)
      return "";
    const passed = r.checks.filter((c) => !!c.ok);
    if (!passed.length)
      return "";
    const items = passed.map((c) => {
      const detail = c.detail || "OK";
      return `<span class="recon-passed-item"
      title="${escHtml(_histReconcileLabel(c.name) + ": " + detail)}">
      <i class="ti ti-check"></i> ${escHtml(_histReconcileLabel(c.name))}</span>`;
    }).join("");
    return `<div class="hist-recon-passed">${items}</div>`;
  }
  function _histDetailsHtml(s) {
    const expanded = _histMetricsDetailsExpanded.has(s.label);
    const lbl = escHtml(s.label || "");
    const chev = expanded ? "ti-chevron-down" : "ti-chevron-right";
    const body = expanded ? `<div class="hist-details-body">
      ${_histStatsHtml(s)}
      ${_histReconPassedHtml(s)}
    </div>` : "";
    return `<div class="hist-details${expanded ? " expanded" : ""}">
    <div class="hist-details-head" role="button" tabindex="0" aria-expanded="${expanded}" onclick="event.stopPropagation();_histToggleMetrics('${lbl}')"
         onkeydown="if(event.target===this&&(event.key==='Enter'||event.key===' ')){event.preventDefault();event.stopPropagation();_histToggleMetrics('${lbl}');}">
      <i class="ti ti-chart-bar hist-details-icon" aria-hidden="true"></i>
      <span class="hist-details-label">Metrics &amp; reconciliation</span>
      <i class="ti ${chev} hist-chev hist-details-chev" aria-hidden="true"></i>
    </div>
    ${body}
  </div>`;
  }
  function _histToggleAgentTime(label) {
    if (_histAgentTimeExpanded.has(label)) {
      _histAgentTimeExpanded.delete(label);
    } else {
      _histAgentTimeExpanded.add(label);
      _histLoadRunStats(label);
    }
    _histRenderLedger(_histLedgerData);
  }
  function _histToggleMetrics(label) {
    if (_histMetricsDetailsExpanded.has(label)) {
      _histMetricsDetailsExpanded.delete(label);
    } else {
      _histMetricsDetailsExpanded.add(label);
      _histLoadRunStats(label);
    }
    _histRenderLedger(_histLedgerData);
  }
  function _histRecoveryBtnHtml(s, opts) {
    if (_histIsLocked(s.lifecycle_state))
      return "";
    const state = (s.lifecycle_state || "").toLowerCase();
    const lbl = escHtml(s.label || "");
    const reconcileBtn = `<button type="button" class="hist-head-btn hist-head-btn--reconcile"
      onclick="event.stopPropagation();smgmtReconcileSprint('${lbl}')"
      title="Reconcile this sprint's DB state against GitHub truth">
      <i class="ti ti-git-compare"></i> Reconcile</button>`;
    if (opts && opts.menu)
      return state === "running" ? "" : reconcileBtn;
    if (_histSprintFailed(s) || state === "needs_rework" || state === "failed" || state === "cancelled") {
      return reconcileBtn;
    }
    if (state === "ready_to_merge") {
      return `${reconcileBtn}<button type="button" class="hist-head-btn hist-head-btn--bulk"
      onclick="event.stopPropagation();smgmtFinishSprint('${lbl}')"
      title="Complete sprint: merge to develop">
      <i class="ti ti-circle-check"></i> Complete</button>`;
    }
    if (state === "draft" && s.parent) {
      const runDisabled = _smgmtAnySprintRunning ? "disabled" : "";
      const runTitle = _smgmtAnySprintRunning ? 'title="Cannot run: another sprint is currently running."' : "";
      return `${reconcileBtn}<button type="button" class="hist-head-btn hist-head-btn--bulk" ${runDisabled} ${runTitle}
      onclick="event.stopPropagation();smgmtRunSprint('${lbl}')">
      <i class="ti ti-player-play"></i> Run</button>`;
    }
    if (state === "running")
      return "";
    return reconcileBtn;
  }
  function _histDeleteBtnHtml(s, opts) {
    if (_histIsLocked(s.lifecycle_state))
      return "";
    const state = (s.lifecycle_state || "").toLowerCase();
    const actionable = /* @__PURE__ */ new Set([
      "needs_rework",
      "failed",
      "cancelled",
      "ready_to_merge",
      "completed",
      "partial_finished"
    ]);
    if (!actionable.has(state))
      return "";
    const lbl = escHtml(s.label || "");
    if (opts && opts.menu) {
      return `<button type="button" class="hist-head-btn hist-head-btn--delete"
    onclick="event.stopPropagation();smgmtDeleteSprint('${lbl}')"
    title="Delete sprint"><i class="ti ti-trash"></i> Delete</button>`;
    }
    return `<button type="button" class="hist-head-btn hist-head-btn--delete-icon" aria-label="Delete sprint"
    onclick="event.stopPropagation();smgmtDeleteSprint('${lbl}')"
    title="Delete sprint"><i class="ti ti-trash"></i></button>`;
  }
  var _histActionErr = {};
  function _histPrimaryAction(s) {
    const lbl = escHtml(s && s.label || "");
    switch (_histDS(s)) {
      case "needs_signoff":
        return { text: "Sign off", icon: "ti-circle-check", onclick: `smgmtFinishSprint('${lbl}')` };
      case "ready_to_merge":
        return { text: "Finish to develop", icon: "ti-git-merge", onclick: `smgmtFinishSprint('${lbl}')` };
      case "failed":
      case "partial":
        return { text: "Retry failed", icon: "ti-refresh", onclick: `_histRetryFailed('${lbl}')` };
      case "running":
        return { text: "View run", icon: "ti-player-play", onclick: "_smgmtShowSubView('running')" };
      default:
        return null;
    }
  }
  function _histPrimaryBtnHtml(s) {
    const a = _histPrimaryAction(s);
    if (!a)
      return "";
    return `<button type="button" class="hist-head-btn hist-primary-btn" data-ref="history.primary-action"
    onclick="event.stopPropagation();${a.onclick}"><i class="ti ${a.icon}"></i> ${a.text}</button>`;
  }
  function _histMenuHtml(s, bulkBtn, recoveryBtn, deleteBtn) {
    const logs = `<a class="hist-menu-item" href="${escHtml(_histLogsUrl(s))}" onclick="event.stopPropagation()"><i class="ti ti-list-details"></i> Logs</a>`;
    const items = [logs, recoveryBtn, bulkBtn || "", deleteBtn].join("");
    return `<details class="hist-menu" data-ref="history.card-menu" onclick="event.stopPropagation()">
    <summary class="hist-head-btn hist-menu-btn" title="More actions" aria-label="More actions"><i class="ti ti-dots"></i></summary>
    <div class="hist-menu-pop">${items}</div>
  </details>`;
  }
  async function _histRetryFailed(label) {
    const s = (_histLedgerData || []).find((x) => x.label === label) || { label };
    delete _histActionErr[label];
    try {
      const resp = await fetch(`/api/sprints/${encodeURIComponent(label)}/rerun`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repo: _histRepo(s) || _cachedFullRepo[_slug] || null })
      });
      if (!resp.ok)
        throw new Error("Retry failed (" + resp.status + ")");
      _histResetLedgerCache();
      const repo = _cachedFullRepo[_slug];
      if (repo)
        await _histLoadLedger2(repo, { force: true });
    } catch (e) {
      _histActionErr[label] = e && e.message || "Retry failed";
      _histRenderLedger(_histLedgerData);
    }
  }
  function _histActionErrHtml(s) {
    const m = _histActionErr[s.label];
    return m ? `<div class="hist-act-err" role="alert">${escHtml(m)}</div>` : "";
  }
  function _histRowPrSumHtml(s) {
    let html = "";
    const pr = _histPrUrl(s);
    if (pr) {
      html += `<a class="hist-row-link" href="${escHtml(pr)}" target="_blank" rel="noopener" onclick="event.stopPropagation()" title="Open sprint PR">PR${s.pr_number ? " #" + s.pr_number : ""}</a>`;
    }
    const sum = _histSummaryUrl(s);
    if (sum) {
      html += `<a class="hist-row-link" href="${escHtml(sum)}" target="_blank" rel="noopener" onclick="event.stopPropagation()" title="Open sprint summary">${s.summary_issue_num ? "#" + s.summary_issue_num : "Summary"}</a>`;
    }
    return html;
  }
  function _histRowHtml(s, group, o) {
    o = o || {};
    const lbl = escHtml(s.label || "");
    const expanded = _histExpanded.has(s.label);
    const chev = expanded ? "ti-chevron-down" : "ti-chevron-right";
    const display = typeof sprintLabelDisplay === "function" ? sprintLabelDisplay(s.label) : s.label || "";
    const menu = _histMenuHtml(
      s,
      o.bulkCompleteBtn,
      _histRecoveryBtnHtml(s, { menu: true }),
      _histDeleteBtnHtml(s, { menu: true })
    );
    const from = o.fromLine ? ` <span class="hist-child-from">${escHtml(o.fromLine)}</span>` : "";
    return `<div class="hist-row${o.child ? " hist-row--child" : ""}" role="button" tabindex="0" aria-expanded="${expanded}" onclick="_histToggleCard('${lbl}')"
       onkeydown="if(event.target===this&&(event.key==='Enter'||event.key===' ')){event.preventDefault();_histToggleCard('${lbl}');}">
    <i class="ti ${chev} hist-chev"></i>
    ${_histStateChip(s.lifecycle_state, s)}
    <span class="hist-row-title">${escHtml(display)}${from}</span>
    ${_histHeadStatsHtml(s, group)}
    <span class="hist-row-right">${_histRowPrSumHtml(s)}${_histPrimaryBtnHtml(s)}${menu}</span>
  </div>`;
  }
  function _histCardHtml(s, opts) {
    opts = opts || {};
    const locked = _histIsLocked(s.lifecycle_state);
    const child = _histIsChild(s.label);
    const expanded = _histExpanded.has(s.label);
    const cls = ["hist-card"];
    if (locked)
      cls.push("locked");
    if (child)
      cls.push("child");
    if (expanded)
      cls.push("expanded");
    const lifecycle = (s.lifecycle_state || "").toLowerCase();
    const dstate = s.display_state || lifecycle;
    if (dstate === "completed")
      cls.push("settled");
    if (dstate === "ready_to_merge")
      cls.push("ready");
    if (s.display_state)
      cls.push("ds-" + s.display_state);
    const lbl = escHtml(s.label || "");
    if (expanded && !(s.label in _histRunStats))
      _histLoadRunStats(s.label);
    const body = expanded ? `<div class="hist-card-body">
      ${_histWhatListHtml(s)}
      ${_histCardOutcomeHtml(s, null)}
      ${_histDetailsHtml(s)}
      ${locked ? _histLinksHtml(s) : ""}
    </div>` : "";
    return `<div class="${cls.join(" ")}"${opts.dataKind && !expanded ? ` data-kind="${opts.dataKind}"` : ""} data-label="${lbl}" data-ref="${opts.dataRef || "history.sprint-card"}">
    ${_histRowHtml(s, null, { bulkCompleteBtn: opts.bulkCompleteBtn, child })}
    ${_histActionErrHtml(s)}
    ${_histFailedInlineHtml(s)}
    ${body}
  </div>`;
  }
  function _histToggleCard(label) {
    if (_histExpanded.has(label)) {
      _histExpanded.delete(label);
    } else {
      _histExpanded.add(label);
      _histLoadRunStats(label);
    }
    _histRenderLedger(_histLedgerData);
  }
  function _histToggleGroup(baseLabel) {
    _histToggleCard(baseLabel);
  }
  function _histLabelParts(label) {
    const m = /^sprint-(\d+)(?:\.(\d+))?$/.exec(label || "");
    if (!m)
      return { base: label || "", sub: 0, baseNum: 0 };
    return {
      base: `sprint-${m[1]}`,
      sub: m[2] ? parseInt(m[2], 10) : 0,
      baseNum: parseInt(m[1], 10)
    };
  }
  function _histGroupMembers(group) {
    const out = [];
    if (group.baseSprint)
      out.push(group.baseSprint);
    if (group.children)
      out.push(...group.children);
    return out;
  }
  function _histGroupSprints(sprints) {
    const byBase = /* @__PURE__ */ new Map();
    const groupOrder = [];
    for (let i = 0; i < sprints.length; i++) {
      const s = sprints[i];
      const { base, sub } = _histLabelParts(s.label);
      if (!byBase.has(base)) {
        byBase.set(base, { baseSprint: null, children: [], order: i });
        groupOrder.push(base);
      }
      const g = byBase.get(base);
      if (sub === 0)
        g.baseSprint = s;
      else
        g.children.push(s);
      g.order = Math.min(g.order, i);
    }
    const _UNSETTLED = /* @__PURE__ */ new Set([
      "needs_rework",
      "failed",
      "cancelled",
      "ready_to_merge",
      "running"
    ]);
    const _groupUnsettled = (g) => [g.baseSprint, ...g.children || []].filter(Boolean).some((s) => _UNSETTLED.has((s.lifecycle_state || "").toLowerCase()));
    groupOrder.sort((a, b) => {
      const ua = _groupUnsettled(byBase.get(a)) ? 0 : 1;
      const ub = _groupUnsettled(byBase.get(b)) ? 0 : 1;
      if (ua !== ub)
        return ua - ub;
      return byBase.get(a).order - byBase.get(b).order;
    });
    return groupOrder.map((baseLabel) => {
      const g = byBase.get(baseLabel);
      g.children.sort(
        (a, b) => _histLabelParts(a.label).sub - _histLabelParts(b.label).sub
      );
      return { baseLabel, baseSprint: g.baseSprint, children: g.children };
    });
  }
  function _histGroupNeedsBulkComplete(group) {
    const children = group.children || [];
    if (!children.length || !group.baseSprint)
      return false;
    const members = [group.baseSprint, ...children];
    return members.some((s) => {
      const st = (s.lifecycle_state || "").toLowerCase();
      return st !== "completed" && st !== "deleted";
    });
  }
  function _histChildRunFinished(s) {
    const st = (s.lifecycle_state || "").toLowerCase();
    return [
      "completed",
      "deleted",
      "ready_to_merge",
      "needs_rework",
      "failed",
      "cancelled",
      "partial_finished"
    ].includes(st);
  }
  function _histChildSprintsAllCompleted(group) {
    const children = group.children || [];
    if (!children.length)
      return false;
    return children.every((s, i) => {
      if (_histChildRunFinished(s))
        return true;
      return children.slice(i + 1).some((later) => _histChildRunFinished(later));
    });
  }
  function _histChildSprintsStillRunning(group) {
    const active = /* @__PURE__ */ new Set(["running", "draft", "planned"]);
    return (group.children || []).some(
      (s) => active.has((s.lifecycle_state || "").toLowerCase())
    );
  }
  function _histBulkCompleteBtnHtml(group) {
    if (!group.children?.length || !group.baseSprint)
      return "";
    if (!_histGroupNeedsBulkComplete(group))
      return "";
    const lbl = escHtml(group.baseLabel || "");
    if (_histChildSprintsStillRunning(group)) {
      return `<button type="button" class="hist-head-btn hist-head-btn--bulk" disabled
            title="Wait for child sprint runs to finish before bulk completing">
      <i class="ti ti-circle-check"></i> Bulk complete
    </button>`;
    }
    if (!_histChildSprintsAllCompleted(group)) {
      return `<button type="button" class="hist-head-btn hist-head-btn--bulk" disabled
            title="Complete all child sprints before bulk completing">
      <i class="ti ti-circle-check"></i> Bulk complete
    </button>`;
    }
    return `<button type="button" class="hist-head-btn hist-head-btn--bulk"
          onclick="event.stopPropagation();smgmtBulkCompleteSprint('${lbl}')"
          title="Complete parent and all child sprints">
    <i class="ti ti-circle-check"></i> Bulk complete
  </button>`;
  }
  function _histGroupHasActionable(group) {
    return _histGroupMembers(group).some((s) => {
      const st = (s && s.lifecycle_state || "").toLowerCase();
      return _HIST_INBOX_STATES.has(st);
    });
  }
  function _histGroupHtml(group) {
    const bulkBtn = _histBulkCompleteBtnHtml(group);
    const children = group.children || [];
    if (!group.baseSprint) {
      return children.map(
        (c) => _histChildCardHtml(c, group, { dataRef: "history.sprint-card" })
      ).join("");
    }
    if (children.length) {
      const baseLbl = group.baseLabel || group.baseSprint.label || "";
      const groupCls = "hist-sprint-group" + (_histExpanded.has(baseLbl) ? "" : " collapsed");
      const childHtml = children.map((c) => _histChildCardHtml(c, group)).join("");
      const parentCard = _histChildCardHtml(group.baseSprint, group, {
        isLineageParent: true,
        bulkCompleteBtn: bulkBtn,
        dataRef: "history.sprint-card",
        nestedHtml: `<div class="hist-child-wrap">${childHtml}</div>`
      });
      return `<div class="${groupCls}" data-group="${escHtml(baseLbl)}">${parentCard}</div>`;
    }
    return _histIsChild(group.baseSprint.label) ? _histChildCardHtml(group.baseSprint, group, {
      dataRef: "history.sprint-card"
    }) : _histCardHtml(group.baseSprint, { bulkCompleteBtn: bulkBtn });
  }
  function _histToggleFold(id) {
    if (_histFoldExpanded.has(id))
      _histFoldExpanded.delete(id);
    else
      _histFoldExpanded.add(id);
    _histRenderLedger(_histLedgerData);
  }
  function _histToolbarHtml(legendHtml, tidyHtml) {
    const item = (icon, label, onclick, extra) => `<button type="button" class="hist-menu-item" ${extra || ""} onclick="${onclick}"><i class="ti ${icon}"></i> ${label}</button>`;
    return `<div class="hist-toolbar"><details class="hist-menu hist-toolbar-menu" data-ref="history.toolbar-menu">
    <summary class="hist-head-btn hist-menu-btn" title="More actions" aria-label="More actions"><i class="ti ti-dots"></i></summary>
    <div class="hist-menu-pop">
      ${tidyHtml || ""}
      ${item("ti-circle-check", "Sign off all ready", "_histBulkSignOff()", 'id="hist-bulk-signoff-btn"')}
      ${item("ti-refresh", "Refresh all", "_histForceRefresh()", 'id="hist-refresh-btn"')}
      ${item("ti-download", "Export CSV", "_histCsvExport()")}
      ${item("ti-upload", "Import CSV", "document.getElementById('hist-csv-file').click()")}
      ${legendHtml || ""}
    </div>
  </details></div>`;
  }
  async function _histScanStale2() {
    const repo = _cachedFullRepo[_slug];
    if (!repo)
      return;
    const btn = document.getElementById("ps-stale-scan-btn");
    if (btn) {
      btn.disabled = true;
    }
    try {
      const resp = await fetch(
        "/scan-stale-branches?repo=" + encodeURIComponent(repo)
      );
      if (resp.ok) {
        const data = await resp.json();
        _histStaleBySprint = data.by_sprint || {};
        if (_histLedgerData && _histLedgerData.length) {
          _histRenderLedger(_histLedgerData);
        }
      }
    } catch (_) {
    } finally {
      const b = document.getElementById("ps-stale-scan-btn");
      if (b) {
        b.disabled = false;
      }
    }
  }
  async function _histClearStaleLabels(label) {
    const repo = _cachedFullRepo[_slug];
    if (!repo)
      return;
    const s = (_histLedgerData || []).find((x) => x.label === label);
    if (!s || !s.reconciliation)
      return;
    const staleCheck = (s.reconciliation.checks || []).find(
      (c) => !c.ok && c.name === "stale_labels"
    );
    if (!staleCheck)
      return;
    const tickets = Array.isArray(staleCheck.tickets) ? staleCheck.tickets : [];
    try {
      const resp = await fetch(
        "/api/sprints/" + encodeURIComponent(label) + "/clear-stale-labels",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ project: repo, tickets })
        }
      );
      if (resp.ok) {
        await _histLoadLedger2();
      }
    } catch (_) {
    }
  }
  async function _histCleanupStale(label) {
    const repo = _cachedFullRepo[_slug];
    const g = _histStaleBySprint[label];
    if (!repo || !g)
      return;
    const branches = g.branches || [];
    let plan;
    try {
      const resp = await fetch("/cleanup-stale-branches", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repo, branches, confirm: false })
      });
      if (!resp.ok)
        return;
      plan = await resp.json();
    } catch (_) {
      return;
    }
    const toDelete = plan.to_delete || [];
    const skipped = plan.skipped_unmerged || [];
    if (!toDelete.length && !skipped.length)
      return;
    let msg = toDelete.length ? "Delete " + toDelete.length + " merged branch" + (toDelete.length !== 1 ? "es" : "") + "?\n\n" + toDelete.join("\n") : "No merged branches to delete for this sprint.";
    if (skipped.length) {
      msg += "\n\nSkipped (unmerged, never deleted):\n" + skipped.join("\n");
    }
    if (!confirm(msg))
      return;
    if (!toDelete.length)
      return;
    try {
      const resp = await fetch("/cleanup-stale-branches", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repo, branches, confirm: true })
      });
      if (!resp.ok)
        return;
      const result = await resp.json();
      const deleted = new Set(result.deleted || []);
      const remaining = (g.branches || []).filter((b) => !deleted.has(b));
      if (remaining.length) {
        g.branches = remaining;
        g.merged = (g.merged || []).filter((b) => !deleted.has(b));
        g.unmerged = (g.unmerged || []).filter((b) => !deleted.has(b));
        g.count = remaining.length;
      } else {
        delete _histStaleBySprint[label];
      }
      _histRenderLedger(_histLedgerData);
    } catch (_) {
    }
  }
  var _HIST_STATUS_CHIPS = [
    ["all", "All"],
    ["failed", "Failed tickets"],
    ["partial", "Partial"],
    ["ready", "Ready to merge"],
    ["uat", "Waiting UAT"],
    ["signoff", "Needs sign off"],
    ["done", "Done"]
  ];
  function _histSprintMatchesStatus(s, key) {
    if (key === "all")
      return true;
    if (s && s.display_state) {
      const ds = s.display_state;
      if (key === "failed")
        return ds === "failed";
      if (key === "partial")
        return ds === "partial";
      if (key === "ready")
        return ds === "ready_to_merge";
      if (key === "uat" || key === "signoff")
        return ds === "needs_signoff";
      if (key === "done")
        return ds === "completed";
      return true;
    }
    const st = (s && s.lifecycle_state || "").toLowerCase();
    if (key === "failed") {
      return _histSprintFailed(s) || Array.isArray(s.failed_tickets) && s.failed_tickets.length > 0;
    }
    if (key === "partial")
      return st === "partial_finished";
    if (key === "ready")
      return st === "ready_to_merge";
    if (key === "uat" || key === "signoff")
      return st === "waiting_uat" || st === "uat";
    if (key === "done")
      return st === "completed" || st === "finished";
    return true;
  }
  function _histSprintMatchesText(s, text) {
    const q = (text || "").trim().toLowerCase();
    if (!q)
      return true;
    const hay = [s.label, sprintLabelDisplay(s.label || "")];
    for (const i of Array.isArray(s.issues) ? s.issues : []) {
      hay.push("#" + (i.number != null ? i.number : i.issue), i.title);
    }
    return hay.some((h) => h != null && String(h).toLowerCase().includes(q));
  }
  function _histFilterGroups(groups, status, text) {
    return groups.filter(
      (g) => _histGroupMembers(g).some(
        (s) => s && _histSprintMatchesStatus(s, status) && _histSprintMatchesText(s, text)
      )
    );
  }
  function _histChipCount(sprints, key) {
    if (_histCounts && Number.isFinite(_histCounts[key]))
      return _histCounts[key];
    if (key === "all")
      return Math.max(_histTotal, sprints.length);
    return sprints.filter((s) => _histSprintMatchesStatus(s, key)).length;
  }
  function _histRenderFilters(sprints) {
    const box = document.getElementById("hist-status-chips");
    if (!box)
      return;
    box.setAttribute && box.setAttribute("role", "group");
    box.innerHTML = _HIST_STATUS_CHIPS.map(([key, label]) => {
      const on = key === _histStatusFilter;
      return `<button type="button" class="hist-status-chip${on ? " on" : ""}" data-status="${key}" aria-pressed="${on}" onclick="_histSetStatusFilter('${key}')">${label} <span class="hist-chip-count">${_histChipCount(sprints, key)}</span></button>`;
    }).join("");
  }
  function _histSetStatusFilter(key) {
    _histStatusFilter = key;
    _histRenderLedger(_histLedgerData);
  }
  function _histSearchChange(value) {
    _histSearchText = value || "";
    _histRenderLedger(_histLedgerData);
  }
  function _histToggleTidy() {
    _histTidyOpen = !_histTidyOpen;
    _histRenderLedger(_histLedgerData);
  }
  function _histTidyItems(sprints) {
    const items = (sprints || []).filter((s) => s.display_state !== "deleted").map((s) => ({ s, n: _histLooseEndCount(s) })).filter((x) => x.n > 0);
    return { items, total: items.reduce((a, x) => a + x.n, 0) };
  }
  function _histTidyMenuHtml(sprints) {
    const { items, total } = _histTidyItems(sprints);
    if (!total)
      return "";
    const rows = items.map(({ s, n }) => {
      const lbl = escHtml(s.label || "");
      const clear = (s.reconciliation?.checks || []).some(
        (c) => !c.ok && c.name === "stale_labels"
      ) ? ` <button type="button" class="btn-ghost" onclick="_histClearStaleLabels('${lbl}')">Clear labels</button>` : "";
      const clean = (_histStaleBySprint[s.label] || {}).count ? ` <button type="button" class="btn-ghost" onclick="_histCleanupStale('${lbl}')">Clean up</button>` : "";
      return `<li><a href="#" class="hist-tidy-link" onclick="event.preventDefault();_histFocusLabel('${lbl}')">${escHtml(sprintLabelDisplay(s.label || ""))}</a>: ${n} to tidy${clear}${clean}</li>`;
    }).join("");
    return `<div class="hist-tidy" data-ref="history.tidy-chip">
    <button type="button" class="hist-menu-item hist-tidy-chip" aria-expanded="${_histTidyOpen}" onclick="event.stopPropagation();_histToggleTidy()">\u26A0 ${total} to tidy</button>
    ${_histTidyOpen ? `<ul class="hist-tidy-list">${rows}</ul>` : ""}
  </div>`;
  }
  var _HIST_NEEDS_ORDER = ["running", "ready_to_merge", "needs_signoff", "partial", "failed"];
  var _HIST_DONE_VISIBLE = 10;
  var _histShowOlder = false;
  var _HIST_LIFECYCLE_TO_DISPLAY = {
    running: "running",
    draft: "running",
    planned: "running",
    ready_to_merge: "ready_to_merge",
    waiting_uat: "needs_signoff",
    uat: "needs_signoff",
    failed: "failed",
    needs_rework: "failed",
    cancelled: "failed",
    partial_finished: "partial",
    completed: "completed",
    finished: "completed",
    deleted: "deleted"
  };
  function _histDS(s) {
    if (!s)
      return "";
    return s.display_state || _HIST_LIFECYCLE_TO_DISPLAY[(s.lifecycle_state || "").toLowerCase()] || "";
  }
  function _histIsNeedsYou(s) {
    return _HIST_NEEDS_ORDER.includes(_histDS(s));
  }
  function _histBadgeCounts(sprints) {
    const rows = sprints || _histLedgerData || [];
    let failed = 0;
    let signoff = 0;
    for (const s of rows) {
      if (s && s.display_state === "failed")
        failed += 1;
      else if (s && s.display_state === "needs_signoff")
        signoff += 1;
    }
    return { failed, signoff };
  }
  function _histIsLineage(g) {
    return !!(g.baseSprint && (g.children || []).length);
  }
  function _histGroupRank(g) {
    const ranks = _histGroupMembers(g).filter(_histIsNeedsYou).map((s) => _HIST_NEEDS_ORDER.indexOf(_histDS(s)));
    return ranks.length ? Math.min(...ranks) : 99;
  }
  function _histNeedsYouHtml(groups) {
    const needs = groups.filter((g) => _histGroupMembers(g).some(_histIsNeedsYou)).sort((a, b) => {
      const d = _histGroupRank(a) - _histGroupRank(b);
      return d || _histLabelParts(b.baseLabel).baseNum - _histLabelParts(a.baseLabel).baseNum;
    });
    if (!needs.length)
      return "";
    const cards = needs.map((g) => {
      if (_histIsLineage(g) || !g.baseSprint)
        return _histGroupHtml(g);
      return _histCardHtml(g.baseSprint, {
        bulkCompleteBtn: _histBulkCompleteBtnHtml(g)
      });
    }).join("");
    return `<section class="hist-needs" data-ref="history.needs-you">
    <h3 class="hist-section-title">Needs you <span class="hist-section-count">${needs.length}</span></h3>
    ${cards}
  </section>`;
  }
  function _histDoneRowHtml(s) {
    return _histCardHtml(s, { dataKind: "done-row" });
  }
  function _histDoneHtml(groups) {
    const done = groups.filter((g) => !_histGroupMembers(g).some(_histIsNeedsYou)).sort(
      (a, b) => _histLabelParts(b.baseLabel).baseNum - _histLabelParts(a.baseLabel).baseNum
    );
    if (!done.length)
      return "";
    const shown = _histShowOlder ? done : done.slice(0, _HIST_DONE_VISIBLE);
    const older = done.length - shown.length;
    const link = older > 0 ? `<button type="button" class="hist-show-older" data-ref="history.show-older" onclick="_histToggleOlder()">Show ${older} older sprint${older !== 1 ? "s" : ""}</button>` : _histShowOlder && done.length > _HIST_DONE_VISIBLE ? `<button type="button" class="hist-show-older" onclick="_histToggleOlder()">Show fewer</button>` : "";
    const rows = shown.map(
      (g) => _histIsLineage(g) || !g.baseSprint ? _histGroupHtml(g) : _histDoneRowHtml(g.baseSprint)
    ).join("");
    return `<section class="hist-done" data-ref="history.done">${rows}${link}</section>`;
  }
  function _histToggleOlder() {
    _histShowOlder = !_histShowOlder;
    _histRenderLedger(_histLedgerData);
  }
  function _histRenderLedger(sprints) {
    const el = document.getElementById("hist-ledger");
    if (!el)
      return;
    if (!sprints || !sprints.length) {
      const emptyMsg = _histShowClosed ? "No sprint history yet. Finished and deleted sprints appear here." : "Inbox clear. No sprints need action. Toggle Show completed for the archive.";
      el.innerHTML = `<div class="hist-ledger-empty" role="status">
      <i class="ti ti-inbox-off" aria-hidden="true"></i>
      <span>${emptyMsg}</span>
    </div>`;
      return;
    }
    _histRenderFilters(sprints);
    const groups = _histFilterGroups(
      _histGroupSprints(sprints),
      _histStatusFilter,
      _histSearchText
    );
    if (!groups.length) {
      el.innerHTML = _histToolbarHtml(_histLegendHtml(), _histTidyMenuHtml(sprints)) + `<div class="hist-ledger-empty" role="status" data-ref="history.empty">
        <i class="ti ti-inbox-off" aria-hidden="true"></i>
        <span>No sprints match the current filter.</span>
      </div>`;
      return;
    }
    const bodyHtml = _histNeedsYouHtml(groups) + (_histShowClosed ? _histDoneHtml(groups) : "");
    el.innerHTML = _histToolbarHtml(_histLegendHtml(), _histTidyMenuHtml(sprints)) + bodyHtml + _histLoadMoreHtml();
  }
  function _histFetchT(url, ms) {
    const ctl = typeof AbortController === "function" ? new AbortController() : null;
    const t = ctl ? setTimeout(() => ctl.abort(), ms) : 0;
    return fetch(url, ctl ? { signal: ctl.signal } : void 0).finally(
      () => clearTimeout(t)
    );
  }
  function _histPrefetchLedger(repo) {
    if (!repo)
      return;
    const hasData = (_histLedgerData || []).length > 0;
    const fresh = repo === _histLedgerCacheRepo && Date.now() - _histLedgerCacheAt < _HIST_LEDGER_TTL_MS && hasData;
    if (fresh || _histLedgerInflight)
      return;
    _histLoadLedger2(repo, { background: true });
  }
  async function _histLoadLedger2(repo, opts) {
    opts = opts || {};
    const background = opts.background === true;
    if (!repo) {
      if (!background) {
        _histShowLedgerSkeleton();
        const t = setTimeout(() => {
          const el2 = document.getElementById("hist-ledger");
          if (el2 && el2.innerHTML.includes("hist-ledger-skeleton") && !_cachedFullRepo[_slug])
            el2.innerHTML = _histErrorHtml();
        }, 2e4);
        if (t && t.unref)
          t.unref();
      }
      return;
    }
    const el = document.getElementById("hist-ledger");
    const force = opts.force === true;
    const hasCache = repo === _histLedgerCacheRepo && (_histLedgerData || []).length > 0;
    const fresh = !force && hasCache && Date.now() - _histLedgerCacheAt < _HIST_LEDGER_TTL_MS;
    if (fresh) {
      if (!background && el && !el.querySelector(".hist-card, .hist-sprint-group, .hist-fold")) {
        _histRenderLedger(_histLedgerData);
      }
      return;
    }
    if (_histLedgerInflight) {
      if (!background) {
        if (!hasCache)
          _histShowLedgerSkeleton();
        else
          _histRenderLedger(_histLedgerData);
      }
      await _histLedgerInflight;
      if (!background && (_histLedgerData || []).length) {
        _histRenderLedger(_histLedgerData);
        _smgmtUpdateSubnav();
      }
      return;
    }
    if (!hasCache && !background)
      _histShowLedgerSkeleton();
    else if (hasCache && !background)
      _histRenderLedger(_histLedgerData);
    const gen = _histGen;
    const loadPromise = (async () => {
      try {
        const settingsUrl = `/api/projects/${encodeURIComponent(_slug)}/settings`;
        const activeParam = _histShowClosed ? "" : "&active_only=1";
        const historyUrl = "/api/sprints/history?limit=" + _HIST_PAGE_SIZE + "&offset=0" + activeParam + "&project=" + encodeURIComponent(repo || "");
        const countsUrl = "/api/sprints/history/counts?project=" + encodeURIComponent(repo || "");
        const [sresp, resp, cresp] = await Promise.all([
          _histFetchT(settingsUrl, 5e3).catch(() => null),
          _histFetchT(historyUrl, 2e4),
          _histFetchT(countsUrl, 5e3).catch(() => null)
        ]);
        if (gen !== _histGen)
          return;
        if (cresp && cresp.ok) {
          try {
            _histCounts = await cresp.json();
          } catch (_) {
            _histCounts = null;
          }
        }
        if (sresp && sresp.ok) {
          try {
            const settings = await sresp.json();
            const fs = parseInt(settings.history_fold_size, 10);
            if (!isNaN(fs) && fs > 0)
              _histFoldSize = fs;
            const ttlMin = parseFloat(settings.history_cache_ttl_min);
            if (!isNaN(ttlMin) && ttlMin > 0)
              _HIST_LEDGER_TTL_MS = ttlMin * 6e4;
          } catch (_) {
          }
        }
        if (!resp.ok) {
          if (!hasCache && el && !background) {
            el.innerHTML = _histErrorHtml();
          }
          return;
        }
        const data = await resp.json();
        if (gen !== _histGen)
          return;
        const sprints = data.sprints || [];
        _histLedgerData = sprints;
        globalThis._histLedgerData = sprints;
        _histTotal = Number.isFinite(data.history_total) ? data.history_total : Number.isFinite(data.total) ? data.total : sprints.length;
        _histServerAttention = Number.isFinite(data.needs_attention_count) ? data.needs_attention_count : null;
        if (_histCounts) {
          if (Number.isFinite(_histCounts.all))
            _histTotal = _histCounts.all;
          if (Number.isFinite(_histCounts.needs_attention))
            _histServerAttention = _histCounts.needs_attention;
        }
        _histHasCursor = "next_cursor" in data;
        _histNextCursor = data.next_cursor || null;
        _histLoadMoreFailed = false;
        _histSeedRunStatsFromInline(sprints);
        _histLedgerCacheRepo = repo;
        _histLedgerCacheAt = Date.now();
        const histOpen = document.getElementById("smgmt-subview-history")?.classList.contains("show");
        if (!background || histOpen) {
          _histRenderLedger(sprints);
          _smgmtUpdateSubnav();
        }
      } catch (_) {
        if (!hasCache && el && !background) {
          el.innerHTML = _histErrorHtml();
        }
      } finally {
        if (_histLedgerInflight === loadPromise)
          _histLedgerInflight = null;
      }
    })();
    _histLedgerInflight = loadPromise;
    await loadPromise;
  }
  function _histMergePage(existing, page) {
    const key = (x) => (x.project || "") + "\0" + (x.label || "");
    const seen = new Set(existing.map(key));
    const out = existing.slice();
    for (const x of page || []) {
      if (!seen.has(key(x))) {
        seen.add(key(x));
        out.push(x);
      }
    }
    return out;
  }
  async function _histLoadMore() {
    const repo = _cachedFullRepo[_slug];
    if (!repo || _histLoadingMore || _histHasCursor && !_histNextCursor)
      return;
    _histLoadingMore = true;
    _histLoadMoreFailed = false;
    _histRenderLedger(_histLedgerData);
    try {
      const activeParam = _histShowClosed ? "" : "&active_only=1";
      const resp = await fetch(
        "/api/sprints/history?limit=" + _HIST_PAGE_SIZE + (_histHasCursor ? "&cursor=" + encodeURIComponent(_histNextCursor || "") : "&offset=" + _histLedgerData.length) + activeParam + "&project=" + encodeURIComponent(repo)
      );
      if (!resp.ok)
        throw new Error("http " + resp.status);
      const data = await resp.json();
      const page = data.sprints || [];
      _histSeedRunStatsFromInline(page);
      _histLedgerData = _histMergePage(_histLedgerData, page);
      globalThis._histLedgerData = _histLedgerData;
      if (Number.isFinite(data.history_total))
        _histTotal = data.history_total;
      else if (Number.isFinite(data.total))
        _histTotal = data.total;
      _histNextCursor = data.next_cursor || null;
      if (!page.length || _histHasCursor && !_histNextCursor)
        _histTotal = _histLedgerData.length;
    } catch (_) {
      _histLoadMoreFailed = true;
    } finally {
      _histLoadingMore = false;
      _histRenderLedger(_histLedgerData);
    }
  }
  function _histLoadMoreHtml() {
    const remaining = _histTotal - (_histLedgerData || []).length;
    if ((remaining <= 0 || _histHasCursor && !_histNextCursor) && !_histLoadMoreFailed)
      return "";
    const err = _histLoadMoreFailed ? `<span class="hist-ledger-error" role="alert">Could not load more sprints. <a href="#" class="hist-ledger-retry" onclick="_histLoadMore();return false;">Retry</a></span>` : "";
    return `<div class="hist-load-more" data-ref="history.load-more">
    <button type="button" class="btn-ghost" ${_histLoadingMore ? "disabled" : ""} onclick="_histLoadMore()">${_histLoadingMore ? "Loading\u2026" : "Show older (" + remaining + " left)"}</button>${err}
  </div>`;
  }
  function _histSyncShowClosedBtn() {
    const btn = document.getElementById("hist-show-closed-btn");
    if (!btn)
      return;
    btn.innerHTML = _histShowClosed ? '<i class="ti ti-eye-off"></i> Active only' : '<i class="ti ti-history"></i> Show completed';
    btn.title = _histShowClosed ? "Show only the action inbox (sprints needing you)" : "Load the full closed-sprint archive";
  }
  function _histToggleShowClosed() {
    _histShowClosed = !_histShowClosed;
    _histSyncShowClosedBtn();
    const repo = _cachedFullRepo[_slug];
    if (repo)
      _histLoadLedger2(repo, { force: true });
  }
  function _histSetTtlMin(min) {
    const m = parseFloat(min);
    if (!isNaN(m) && m > 0)
      _HIST_LEDGER_TTL_MS = m * 6e4;
  }
  function _histForceRefresh() {
    _histResetLedgerCache();
    for (const k of Object.keys(_histRunStats))
      delete _histRunStats[k];
    _histStaleBySprint = {};
    const repo = _cachedFullRepo[_slug];
    if (repo)
      _histLoadLedger2(repo, { force: true });
  }
  function _histBulkSignOffTargets(sprints) {
    const groups = _histGroupSprints(sprints || []).filter(
      _histGroupHasActionable
    );
    const targets = [];
    const skipLabels = /* @__PURE__ */ new Set();
    for (const g of groups) {
      const members = _histGroupMembers(g);
      const rtm = members.filter(
        (s) => (s.lifecycle_state || "").toLowerCase() === "ready_to_merge"
      );
      if (!rtm.length)
        continue;
      const useBulk = (g.children || []).length && g.baseLabel && _histGroupNeedsBulkComplete(g) && _histChildSprintsAllCompleted(g) && !_histChildSprintsStillRunning(g);
      if (useBulk) {
        targets.push({ kind: "bulk", label: g.baseLabel });
        for (const s of members)
          skipLabels.add(s.label);
        continue;
      }
      for (const s of rtm) {
        if (!skipLabels.has(s.label)) {
          targets.push({ kind: "finish", label: s.label });
        }
      }
    }
    return targets.sort((a, b) => {
      const pa = _histLabelParts(a.label);
      const pb = _histLabelParts(b.label);
      if (pa.baseNum !== pb.baseNum)
        return pa.baseNum - pb.baseNum;
      return pa.sub - pb.sub;
    });
  }
  async function _histBulkSignOff() {
    const targets = _histBulkSignOffTargets(_histLedgerData);
    if (!targets.length) {
      alert("No ready-to-merge sprints in the inbox.");
      return;
    }
    const listing = targets.map((t) => {
      const disp = sprintLabelDisplay(t.label);
      return t.kind === "bulk" ? `${disp} (bulk complete lineage)` : disp;
    }).join("\n");
    if (!confirm(
      `Sign off ${targets.length} sprint(s)? Each will run Complete (merge + close UAT).

${listing}`
    )) {
      return;
    }
    if (typeof finishSprintAndWait !== "function") {
      alert("Finish helper unavailable. Refresh the page.");
      return;
    }
    const total = targets.length;
    if (typeof _smgmtBoardLock === "function") {
      _smgmtBoardLock("Signing off ready sprints\u2026", {
        progress: true,
        total,
        clearLog: true,
        showDone: true
      });
    }
    let done = 0;
    let failed = null;
    for (const target of targets) {
      const { label, kind } = target;
      const action = kind === "bulk" ? "Bulk completing" : "Completing";
      if (typeof _smgmtBoardLog === "function") {
        _smgmtBoardLog(`${action} ${sprintLabelDisplay(label)}\u2026`, "step");
      }
      try {
        if (kind === "bulk") {
          if (typeof bulkCompleteLineageAndWait !== "function") {
            throw new Error(
              "Bulk complete helper unavailable. Refresh the page."
            );
          }
          await bulkCompleteLineageAndWait(label);
        } else {
          await finishSprintAndWait(label);
        }
        done += 1;
        if (typeof _smgmtBoardProgress === "function")
          _smgmtBoardProgress(done, total);
        if (typeof _smgmtBoardLog === "function") {
          _smgmtBoardLog(`\u2713 ${sprintLabelDisplay(label)} completed`, "ok");
        }
      } catch (e) {
        failed = { label, message: e.message || String(e) };
        if (typeof _smgmtBoardLog === "function") {
          _smgmtBoardLog(
            `\u2717 ${sprintLabelDisplay(label)}: ${failed.message}`,
            "err"
          );
        }
        break;
      }
    }
    const finishMsg = failed ? `Stopped at ${sprintLabelDisplay(failed.label)}: ${failed.message}` : `Signed off ${done} sprint(s).`;
    if (typeof _smgmtBoardFinish === "function") {
      _smgmtBoardFinish({
        ok: !failed,
        message: finishMsg,
        onDone: () => {
          _histResetLedgerCache();
          const repo = _cachedFullRepo[_slug];
          if (repo)
            _histLoadLedger2(repo, { force: true });
          else
            _histForceRefresh();
          if (typeof loadSprintMgmt === "function")
            loadSprintMgmt(true).catch(() => {
            });
        }
      });
    } else {
      alert(finishMsg);
      _histForceRefresh();
    }
  }

  // apps/dashboard/static/src/sprint-board/finish-modal.js
  function _fsOpen() {
    _setBodyInert(["fs-backdrop", "fs-modal"]);
    document.getElementById("fs-backdrop").classList.remove("hidden");
    document.getElementById("fs-modal").classList.remove("hidden");
  }
  function _fsClose() {
    document.getElementById("fs-backdrop").classList.add("hidden");
    document.getElementById("fs-modal").classList.add("hidden");
    _clearBodyInert();
    if (_fsActiveJob && _fsActiveJob.es) {
      _fsActiveJob.es.close();
      _fsActiveJob.es = null;
    }
    const snap = _fsActiveJob && _fsActiveJob.snapshot;
    if (!snap || snap.status === "done" || snap.status === "error") {
      _fsActiveJob = null;
    }
    _fsLabel = null;
    _fsPreview = null;
  }
  function _fsCatClass(cat) {
    if (cat === "UAT")
      return "rr-cat-uat";
    if (cat === "SIT")
      return "rr-cat-sit";
    if (cat === "needs-rework")
      return "rr-cat-rework";
    if (cat === "sprint-summary")
      return "rr-cat-summary";
    return "rr-cat-queued";
  }
  function _fsSelectAll(checked) {
    document.querySelectorAll("#fs-ticket-list input[type=checkbox]").forEach((cb) => {
      cb.checked = checked;
    });
  }
  function _fsProgressSlot() {
    return document.getElementById("fs-progress");
  }
  function _fsPreviewSlot() {
    return document.getElementById("fs-content");
  }
  function _fsRenderPreviewLoading(current) {
    const loading = document.getElementById("fs-loading");
    if (!loading)
      return;
    loading.innerHTML = renderProgressActivity({
      status: "running",
      mode: "indeterminate",
      current: current || "Loading preview\u2026"
    }, {
      id: "fs-preview-pa",
      hideLog: true
    });
    loading.classList.remove("hidden");
  }
  function _fsEnterProgressView(snap) {
    document.getElementById("fs-loading").classList.add("hidden");
    _fsPreviewSlot() && _fsPreviewSlot().classList.add("hidden");
    document.getElementById("fs-error").classList.add("hidden");
    const slot = _fsProgressSlot();
    if (slot) {
      slot.innerHTML = renderProgressActivity(snap, {
        id: "fs-pa",
        retryFn: "_fsRetry"
      });
      slot.classList.remove("hidden");
    }
    const confirmBtn = document.getElementById("fs-confirm-btn");
    const cancelBtn = document.getElementById("fs-cancel-btn");
    const retryBtn = document.getElementById("fs-retry-btn");
    if (confirmBtn)
      confirmBtn.classList.add("hidden");
    if (cancelBtn)
      cancelBtn.textContent = "Close";
    if (retryBtn)
      retryBtn.classList.add("hidden");
  }
  function _fsUpdateProgress(snap) {
    const slot = _fsProgressSlot();
    if (!slot || slot.classList.contains("hidden"))
      return;
    const patched = patchProgressActivityInPlace("fs-pa", snap, {
      retryFn: "_fsRetry"
    });
    if (!patched) {
      slot.innerHTML = renderProgressActivity(snap, {
        id: "fs-pa",
        retryFn: "_fsRetry"
      });
    }
  }
  function _fsDone(snap) {
    _fsUpdateProgress(snap);
    const cancelBtn = document.getElementById("fs-cancel-btn");
    const retryBtn = document.getElementById("fs-retry-btn");
    if (cancelBtn)
      cancelBtn.textContent = "Close";
    if (retryBtn)
      retryBtn.classList.add("hidden");
    _fsActiveJob = null;
    setTimeout(() => loadSprintMgmt(), 1500);
  }
  function _fsHandleError(snap) {
    _fsUpdateProgress(snap);
    const cancelBtn = document.getElementById("fs-cancel-btn");
    const retryBtn = document.getElementById("fs-retry-btn");
    if (cancelBtn)
      cancelBtn.textContent = "Close";
    if (retryBtn)
      retryBtn.classList.remove("hidden");
  }
  var _FS_MAX_RECONNECTS = 5;
  function _fsConnectStream(owner, repoName, label, attempt = 0) {
    const url = `/api/projects/${encodeURIComponent(owner)}/${encodeURIComponent(repoName)}/sprints/${encodeURIComponent(label)}/finish-stream`;
    const es = new EventSource(url);
    if (_fsActiveJob)
      _fsActiveJob.es = es;
    es.onmessage = (e) => {
      let snap;
      try {
        snap = JSON.parse(e.data);
      } catch {
        return;
      }
      attempt = 0;
      if (snap.ping)
        return;
      if (_fsActiveJob)
        _fsActiveJob.snapshot = snap;
      if (snap.status === "done") {
        es.close();
        if (_fsActiveJob)
          _fsActiveJob.es = null;
        _fsDone(snap);
      } else if (snap.status === "error") {
        es.close();
        if (_fsActiveJob)
          _fsActiveJob.es = null;
        _fsHandleError(snap);
      } else {
        _fsUpdateProgress(snap);
      }
    };
    es.onerror = () => {
      es.close();
      if (!_fsActiveJob)
        return;
      _fsActiveJob.es = null;
      if (attempt < _FS_MAX_RECONNECTS) {
        const job = _fsActiveJob;
        setTimeout(() => {
          if (_fsActiveJob === job)
            _fsConnectStream(owner, repoName, label, attempt + 1);
        }, Math.min(1e3 * 2 ** attempt, 15e3));
      } else {
        _fsHandleError({
          status: "error",
          error: "Lost connection to the server. Reload the page to check the sprint's status."
        });
      }
    };
  }
  function finishSprintAndWait2(label) {
    return new Promise(async (resolve, reject) => {
      const repo = _smgmtRepo();
      if (!repo) {
        reject(new Error("No project loaded"));
        return;
      }
      const parts = repo.split("/");
      const owner = parts[0];
      const repoName = parts.slice(1).join("/");
      try {
        const prevRes = await fetch(
          `/api/projects/${encodeURIComponent(owner)}/${encodeURIComponent(repoName)}/sprints/${encodeURIComponent(label)}/finish-preview`
        );
        if (!prevRes.ok) {
          const err = await prevRes.json().catch(() => ({}));
          throw new Error(err.detail || `Preview failed (HTTP ${prevRes.status})`);
        }
        const preview = await prevRes.json();
        if (preview.conflict_error)
          throw new Error(preview.conflict_error);
        const allTickets = preview.all_tickets || [];
        const bgParams = {
          confirmed: true,
          move_non_uat_to: preview.next_sprint_label || "",
          selected_ticket_numbers: allTickets.map((t) => t.number),
          selected_tickets: allTickets.map((t) => ({
            number: t.number,
            title: t.title || `#${t.number}`
          })),
          merge_pr: !!preview.sprint_pr,
          sprint_pr_url: preview.sprint_pr ? preview.sprint_pr.url : null,
          total: allTickets.length + 2
        };
        const res = await fetch(
          `/api/projects/${encodeURIComponent(owner)}/${encodeURIComponent(repoName)}/sprints/${encodeURIComponent(label)}/finish-bg`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(bgParams)
          }
        );
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || `HTTP ${res.status}`);
        }
        const url = `/api/projects/${encodeURIComponent(owner)}/${encodeURIComponent(repoName)}/sprints/${encodeURIComponent(label)}/finish-stream`;
        const es = new EventSource(url);
        es.onmessage = (e) => {
          let snap;
          try {
            snap = JSON.parse(e.data);
          } catch {
            return;
          }
          if (snap.ping)
            return;
          if (snap.status === "done") {
            es.close();
            resolve(snap);
          } else if (snap.status === "error") {
            es.close();
            reject(new Error(snap.error || "Finish failed"));
          }
        };
        es.onerror = () => {
          es.close();
          reject(new Error("Finish stream disconnected"));
        };
      } catch (e) {
        reject(e);
      }
    });
  }
  async function _fsRetry() {
    if (!_fsActiveJob)
      return;
    const { owner, repoName, label, params } = _fsActiveJob;
    const emptySnap = {
      status: "running",
      mode: "bar",
      done: 0,
      total: params.total || 2,
      current: "Retrying\u2026",
      log_tail: []
    };
    _fsEnterProgressView(emptySnap);
    _fsActiveJob.snapshot = emptySnap;
    try {
      const res = await fetch(
        `/api/projects/${encodeURIComponent(owner)}/${encodeURIComponent(repoName)}/sprints/${encodeURIComponent(label)}/finish-bg`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ...params, confirmed: true })
        }
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }
      _fsConnectStream(owner, repoName, label);
    } catch (e) {
      const slot = _fsProgressSlot();
      if (slot) {
        slot.innerHTML = renderProgressActivity(
          {
            status: "error",
            mode: "bar",
            error: "Retry failed: " + e.message,
            log_tail: []
          },
          { id: "fs-pa", retryFn: "_fsRetry" }
        );
      }
      const retryBtn = document.getElementById("fs-retry-btn");
      if (retryBtn)
        retryBtn.classList.remove("hidden");
    }
  }
  async function smgmtFinishSprint(label) {
    const repo = _smgmtRepo();
    if (!repo)
      return;
    const parts = repo.split("/");
    const owner = parts[0];
    const repoName = parts.slice(1).join("/");
    if (_fsActiveJob && _fsActiveJob.label === label) {
      _fsLabel = label;
      document.getElementById("fs-modal-title").textContent = `Merging ${sprintLabelDisplay(label)}\u2026`;
      _fsOpen();
      const snap = _fsActiveJob.snapshot;
      if (snap) {
        _fsEnterProgressView(snap);
        if (snap.status === "done") {
          _fsDone(snap);
        } else if (snap.status === "error") {
          _fsHandleError(snap);
        } else {
          _fsConnectStream(owner, repoName, label);
        }
      }
      return;
    }
    _fsLabel = label;
    _fsPreview = null;
    document.getElementById("fs-modal-title").textContent = `Merge ${sprintLabelDisplay(label)}?`;
    _fsRenderPreviewLoading("Loading preview\u2026");
    document.getElementById("fs-content").classList.add("hidden");
    document.getElementById("fs-error").classList.add("hidden");
    document.getElementById("fs-error").textContent = "";
    const confirmBtn = document.getElementById("fs-confirm-btn");
    const cancelBtn = document.getElementById("fs-cancel-btn");
    const retryBtn = document.getElementById("fs-retry-btn");
    if (confirmBtn) {
      confirmBtn.classList.remove("hidden");
      confirmBtn.disabled = true;
      confirmBtn.textContent = "Merge Sprint";
    }
    if (cancelBtn)
      cancelBtn.textContent = "Cancel";
    if (retryBtn)
      retryBtn.classList.add("hidden");
    const progSlot = _fsProgressSlot();
    if (progSlot)
      progSlot.classList.add("hidden");
    _fsOpen();
    try {
      const res = await fetch(
        `/api/projects/${encodeURIComponent(owner)}/${encodeURIComponent(repoName)}/sprints/${encodeURIComponent(label)}/finish-preview`
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }
      const preview = await res.json();
      _fsPreview = preview;
      if (preview.conflict_error) {
        throw new Error(preview.conflict_error);
      }
      const listEl = document.getElementById("fs-ticket-list");
      const allTickets = preview.all_tickets || [];
      if (allTickets.length === 0) {
        listEl.innerHTML = '<div style="padding:10px;color:var(--text-muted);font-size:13px">No open tickets in this sprint.</div>';
      } else {
        listEl.innerHTML = allTickets.map((t) => {
          const catClass = _fsCatClass(t.category);
          const catLabel = t.category === "sprint-summary" ? "SUMMARY" : t.category.toUpperCase();
          return `<label class="rr-ticket-row">
          <input type="checkbox" checked data-issue="${t.number}" data-title="${escHtml(t.title)}" onchange="">
          <span class="rr-ticket-num">#${t.number}</span>
          <span class="rr-ticket-title" title="${escHtml(t.title)}">${escHtml(t.title)}</span>
          <span class="rr-ticket-cat ${catClass}">${escHtml(catLabel)}</span>
        </label>`;
        }).join("");
      }
      const actionsEl = document.getElementById("fs-actions");
      const actionRows = [];
      const mergeBranches = preview.merge_branches || [];
      for (const mb of mergeBranches) {
        actionRows.push(
          `<div class="fs-action-row"><i class="ti ti-git-merge"></i> Merge <code>${escHtml(mb.head)}</code> \u2192 <code>${escHtml(mb.base)}</code></div>`
        );
      }
      if (preview.sprint_pr) {
        actionRows.push(`<div class="fs-action-row"><i class="ti ti-git-merge"></i> Merge open PR
        <a href="${escHtml(preview.sprint_pr.url)}" target="_blank" rel="noopener">#${preview.sprint_pr.number}</a></div>`);
      }
      actionRows.push(
        `<div class="fs-action-row"><i class="ti ti-circle-check"></i> Close all ${allTickets.length} sprint ticket${allTickets.length !== 1 ? "s" : ""}</div>`
      );
      actionsEl.innerHTML = actionRows.join("");
      const reworkTickets = preview.rework_tickets || [];
      const warningEl = document.getElementById("fs-rework-warning");
      const warningTextEl = document.getElementById("fs-rework-warning-text");
      const reworkCheckbox = document.getElementById("fs-confirm-rework-checkbox");
      if (reworkTickets.length > 0) {
        warningTextEl.textContent = `${reworkTickets.length} ticket${reworkTickets.length !== 1 ? "s" : ""} will be closed unfinished: ` + reworkTickets.map((t) => `#${t.number}`).join(", ");
        warningEl.classList.remove("hidden");
        if (reworkCheckbox)
          reworkCheckbox.checked = false;
      } else {
        warningEl.classList.add("hidden");
      }
      document.getElementById("fs-loading").classList.add("hidden");
      document.getElementById("fs-content").classList.remove("hidden");
      if (confirmBtn)
        confirmBtn.disabled = false;
    } catch (e) {
      document.getElementById("fs-loading").classList.add("hidden");
      const errEl = document.getElementById("fs-error");
      errEl.textContent = "Failed to load preview: " + e.message;
      errEl.classList.remove("hidden");
    }
  }
  async function _fsConfirm() {
    const repo = _smgmtRepo();
    if (!_fsLabel || !repo || !_fsPreview)
      return;
    const parts = repo.split("/");
    const owner = parts[0];
    const repoName = parts.slice(1).join("/");
    const reworkTickets = _fsPreview.rework_tickets || [];
    const reworkCheckbox = document.getElementById("fs-confirm-rework-checkbox");
    if (reworkTickets.length > 0 && !(reworkCheckbox && reworkCheckbox.checked)) {
      const errEl = document.getElementById("fs-error");
      errEl.textContent = "Check the box to confirm closing unfinished tickets, or cancel and re-run them first.";
      errEl.classList.remove("hidden");
      return;
    }
    const allTickets = _fsPreview.all_tickets || [];
    const selectedTickets = allTickets.map((t) => ({
      number: t.number,
      title: t.title || `#${t.number}`
    }));
    const selectedNums = selectedTickets.map((t) => t.number);
    const confirmBtn = document.getElementById("fs-confirm-btn");
    if (confirmBtn) {
      confirmBtn.disabled = true;
      confirmBtn.textContent = "Starting\u2026";
    }
    const bgParams = {
      move_non_uat_to: _fsPreview.next_sprint_label || "",
      selected_ticket_numbers: selectedNums,
      selected_tickets: selectedTickets,
      merge_pr: !!_fsPreview.sprint_pr,
      sprint_pr_url: _fsPreview.sprint_pr ? _fsPreview.sprint_pr.url : null,
      total: selectedNums.length + 2,
      confirm_rework: reworkTickets.length > 0 && !!(reworkCheckbox && reworkCheckbox.checked)
    };
    try {
      const res = await fetch(
        `/api/projects/${encodeURIComponent(owner)}/${encodeURIComponent(repoName)}/sprints/${encodeURIComponent(_fsLabel)}/finish-bg`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ confirmed: true, ...bgParams })
        }
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        const detail = err.detail;
        const msg = detail && typeof detail === "object" ? detail.message : detail;
        throw new Error(msg || `HTTP ${res.status}`);
      }
      await res.json();
      const initialSnap = {
        status: "running",
        mode: "bar",
        done: 0,
        total: bgParams.total,
        current: "Starting\u2026",
        log_tail: []
      };
      _fsActiveJob = {
        label: _fsLabel,
        owner,
        repoName,
        params: bgParams,
        snapshot: initialSnap,
        es: null
      };
      document.getElementById("fs-modal-title").textContent = `Merging ${sprintLabelDisplay(_fsLabel)}\u2026`;
      _fsEnterProgressView(initialSnap);
      _fsConnectStream(owner, repoName, _fsLabel);
    } catch (e) {
      const errEl = document.getElementById("fs-error");
      errEl.textContent = "Failed to start finish: " + e.message;
      errEl.classList.remove("hidden");
      if (confirmBtn) {
        confirmBtn.classList.remove("hidden");
        confirmBtn.disabled = false;
        confirmBtn.textContent = "Merge Sprint";
      }
    }
  }

  // apps/dashboard/static/src/sprint-board/bulk-complete-modal.js
  function _bcShowPreviewLoading(current) {
    const loading = document.getElementById("bc-loading");
    if (!loading)
      return;
    loading.innerHTML = renderProgressActivity(
      {
        status: "running",
        mode: "indeterminate",
        current: current || "Loading preview\u2026"
      },
      {
        id: "bc-preview-pa",
        hideLog: true
      }
    );
    loading.classList.remove("hidden");
  }
  function _bcOpen() {
    _setBodyInert(["bc-backdrop", "bc-modal"]);
    document.getElementById("bc-backdrop").classList.remove("hidden");
    document.getElementById("bc-modal").classList.remove("hidden");
  }
  function _bcClose() {
    document.getElementById("bc-backdrop").classList.add("hidden");
    document.getElementById("bc-modal").classList.add("hidden");
    _clearBodyInert();
    _bcLabel = null;
    _bcPreview = null;
  }
  function _bcCatClass(cat) {
    if (cat === "UAT")
      return "rr-cat-uat";
    if (cat === "SIT")
      return "rr-cat-sit";
    if (cat === "needs-rework")
      return "rr-cat-rework";
    if (cat === "sprint-summary")
      return "rr-cat-summary";
    return "rr-cat-queued";
  }
  function _bcSelectAll(checked) {
    document.querySelectorAll("#bc-ticket-list input[type=checkbox]").forEach((cb) => {
      cb.checked = checked;
    });
  }
  async function smgmtBulkCompleteSprint(label) {
    const repo = _smgmtRepo();
    if (!repo)
      return;
    _bcLabel = label;
    _bcPreview = null;
    const parts = repo.split("/");
    const owner = parts[0];
    const repoName = parts.slice(1).join("/");
    document.getElementById("bc-modal-title").textContent = `Bulk complete ${sprintLabelDisplay(label)}?`;
    _bcShowPreviewLoading("Loading preview\u2026");
    document.getElementById("bc-content").classList.add("hidden");
    document.getElementById("bc-error").classList.add("hidden");
    document.getElementById("bc-error").textContent = "";
    const confirmBtn = document.getElementById("bc-confirm-btn");
    if (confirmBtn) {
      confirmBtn.disabled = true;
      confirmBtn.textContent = "Bulk complete";
    }
    _bcOpen();
    try {
      const preview = await _bcFetchPreview(owner, repoName, label);
      _bcPreview = preview;
      if (preview.conflict_error) {
        throw new Error(preview.conflict_error);
      }
      const listEl = document.getElementById("bc-ticket-list");
      const allTickets = preview.all_tickets || [];
      const groups = preview.tickets_by_sprint && preview.tickets_by_sprint.length ? preview.tickets_by_sprint : allTickets.length ? [{ label: preview.base_label, tickets: allTickets }] : [];
      const _ticketRow = (t) => {
        const catClass = _bcCatClass(t.category);
        const catLabel = t.category === "sprint-summary" ? "SUMMARY" : t.category.toUpperCase();
        return `<label class="rr-ticket-row">
          <input type="checkbox" checked data-issue="${t.number}" onchange="">
          <span class="rr-ticket-num">#${t.number}</span>
          <span class="rr-ticket-title" title="${escHtml(t.title)}">${escHtml(t.title)}</span>
          <span class="rr-ticket-cat ${catClass}">${escHtml(catLabel)}</span>
        </label>`;
      };
      if (groups.length === 0) {
        listEl.innerHTML = '<div style="padding:10px;color:var(--text-muted);font-size:13px">No open tickets in this sprint lineage.</div>';
      } else {
        listEl.innerHTML = groups.map(
          (g) => `<div style="font-size:12px;font-weight:600;color:var(--text-muted);text-transform:uppercase;letter-spacing:.04em;margin:8px 0 2px">${escHtml(sprintLabelDisplay(g.label))} \xB7 ${g.tickets.length}</div>` + g.tickets.map(_ticketRow).join("")
        ).join("");
      }
      const members = preview.members || [];
      const actionsEl = document.getElementById("bc-actions");
      const actionRows = members.map((m) => {
        const target = m.is_base ? "develop" : sprintLabelDisplay(m.parent);
        let icon, color, note;
        if (m.completed) {
          icon = "ti-circle-check-filled";
          color = "var(--green)";
          note = "completed";
        } else if (m.merged) {
          icon = "ti-git-merge";
          color = "var(--green)";
          note = "merged \u2192 will mark completed";
        } else {
          icon = "ti-circle";
          color = "var(--text-sub)";
          note = "pending";
        }
        return `<div class="fs-action-row"><i class="ti ${icon}" style="color:${color}"></i> ${escHtml(sprintLabelDisplay(m.label))} \u2192 ${escHtml(target)} <span style="color:var(--text-muted);font-size:12px">\xB7 ${note}</span></div>`;
      });
      const memberCount = members.length || (preview.member_labels || []).length;
      actionRows.push(
        `<div class="fs-action-row"><i class="ti ti-circle-check"></i> Close ${allTickets.length} ticket${allTickets.length !== 1 ? "s" : ""} (grouped above; UAT + summary)</div>`,
        `<div class="fs-action-row"><i class="ti ti-flag-check"></i> Mark ${memberCount} sprint${memberCount !== 1 ? "s" : ""} completed</div>`
      );
      actionsEl.innerHTML = actionRows.join("");
      document.getElementById("bc-loading").classList.add("hidden");
      document.getElementById("bc-content").classList.remove("hidden");
      if (confirmBtn)
        confirmBtn.disabled = false;
    } catch (e) {
      document.getElementById("bc-loading").classList.add("hidden");
      const errEl = document.getElementById("bc-error");
      errEl.textContent = "Failed to load preview: " + e.message;
      errEl.classList.remove("hidden");
    }
  }
  async function _bcFetchPreview(owner, repoName, label) {
    const res = await fetch(
      `/api/projects/${encodeURIComponent(owner)}/${encodeURIComponent(repoName)}/sprints/${encodeURIComponent(label)}/bulk-complete-preview`
    );
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      const detail = err.detail || `HTTP ${res.status}`;
      if (res.status === 409 && /merge conflict/i.test(detail)) {
        throw new Error(`Merge conflict, bulk complete stopped: ${detail}`);
      }
      throw new Error(detail);
    }
    return res.json();
  }
  async function bulkCompleteLineageAndWait2(label) {
    const repo = _smgmtRepo();
    if (!repo)
      throw new Error("No project loaded");
    const parts = repo.split("/");
    const owner = parts[0];
    const repoName = parts.slice(1).join("/");
    const preview = await _bcFetchPreview(owner, repoName, label);
    const order = (preview.complete_order || []).slice();
    if (!order.length)
      throw new Error("Nothing to bulk complete");
    for (const sLabel of order) {
      const res = await fetch(
        `/api/projects/${encodeURIComponent(owner)}/${encodeURIComponent(repoName)}/sprints/${encodeURIComponent(sLabel)}/complete-step`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ confirmed: true })
        }
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(
          err.detail || `Failed completing ${sLabel} (HTTP ${res.status})`
        );
      }
    }
    return { label, steps: order.length };
  }
  async function _bcConfirm() {
    const repo = _smgmtRepo();
    if (!_bcLabel || !repo || !_bcPreview)
      return;
    const parts = repo.split("/");
    const owner = parts[0];
    const repoName = parts.slice(1).join("/");
    const label = _bcLabel;
    const order = (_bcPreview.complete_order || []).slice();
    const confirmBtn = document.getElementById("bc-confirm-btn");
    if (confirmBtn) {
      confirmBtn.disabled = true;
      confirmBtn.textContent = "Completing\u2026";
    }
    _bcClose();
    if (order.length === 0) {
      _smgmtShowToast("Nothing to complete.");
      return;
    }
    let doneSteps = 0;
    const totalSteps = order.length + 1;
    _smgmtBoardLock(`Completing ${sprintLabelDisplay(label)}\u2026`, {
      progress: true,
      total: totalSteps,
      clearLog: true,
      showDone: true
      // Done button stays disabled until the run settles
    });
    _smgmtBoardLog("Starting per-step complete (deepest child first)\u2026", "step");
    const _onDone = () => {
      if (typeof globalThis._histResetLedgerCache === "function")
        globalThis._histResetLedgerCache();
      loadSprintMgmt().catch(() => {
      });
    };
    try {
      for (let i = 0; i < order.length; i++) {
        const sLabel = order[i];
        _smgmtBoardLog(`Completing ${sprintLabelDisplay(sLabel)}\u2026`, "step");
        const res = await fetch(
          `/api/projects/${encodeURIComponent(owner)}/${encodeURIComponent(repoName)}/sprints/${encodeURIComponent(sLabel)}/complete-step`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ confirmed: true })
          }
        );
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(
            err.detail || `Failed completing ${sLabel} (HTTP ${res.status})`
          );
        }
        const sd = await res.json();
        doneSteps += 1;
        _smgmtBoardProgress(doneSteps, totalSteps);
        const into = sd.merged ? ` \u2192 merged into ${sd.merged_into}` : "";
        _smgmtBoardLog(`\u2713 ${sprintLabelDisplay(sLabel)} completed${into}`, "ok");
      }
      _smgmtBoardLog("Refreshing board\u2026", "step");
      await loadSprintMgmt();
      doneSteps += 1;
      _smgmtBoardProgress(doneSteps, totalSteps);
      _smgmtBoardLog("\u2713 Complete finished", "ok");
      _smgmtBoardFinish({
        ok: true,
        message: `\u2713 ${sprintLabelDisplay(label)} completed. ${order.length} sprint(s) settled.`,
        onDone: _onDone
      });
    } catch (e) {
      _smgmtBoardLog(`\u2717 ${e.message}`, "err");
      _smgmtBoardFinish({
        ok: false,
        message: "Stopped: " + e.message + "\n\nResolve the conflict manually, then re-run Bulk complete to resume (done steps are skipped).",
        onDone: _onDone
      });
    }
  }

  // apps/dashboard/static/src/sprint-board/reconcile-modal.js
  var _recLabel = null;
  function _recEsc(s) {
    return typeof escHtml === "function" ? escHtml(String(s ?? "")) : String(s ?? "");
  }
  function _recDisplay(label) {
    return typeof sprintLabelDisplay === "function" ? sprintLabelDisplay(label) : label;
  }
  function _recRemove() {
    const bd = document.getElementById("rec-backdrop");
    if (bd)
      bd.remove();
    _recLabel = null;
  }
  function _recClose() {
    _recRemove();
  }
  function _recCheckRow(c) {
    const ok = !!c.ok;
    const icon = ok ? "ti-circle-check" : "ti-alert-triangle";
    const color = ok ? "var(--green)" : "var(--amber)";
    const name = {
      summary_issue: "Summary issue",
      sprint_pr: "Sprint PR",
      stale_labels: "Stale labels"
    }[c.name] || c.name;
    return `<div style="display:flex;gap:8px;align-items:flex-start;padding:4px 0;font-size:13px">
      <i class="ti ${icon}" style="color:${color};margin-top:2px"></i>
      <span><b>${_recEsc(name)}</b>: ${_recEsc(c.detail || (ok ? "ok" : "needs attention"))}</span>
    </div>`;
  }
  function _recRender(preview) {
    const body = document.getElementById("rec-body");
    const applyBtn = document.getElementById("rec-apply-btn");
    if (!body)
      return;
    if (!preview || preview.exists === false) {
      body.innerHTML = `<div style="font-size:13px;color:var(--text-muted)">
      This sprint has no lifecycle row in this dashboard's DB${preview && preview.wrong_project ? " for this project" : ""}, so Reconcile cannot change lifecycle here.
      ${preview && preview.exists === false ? '<div style="margin-top:8px">If git branches are already merged, use <b>Bulk complete</b> on the lineage parent. That seeds the DB row and marks each step completed.</div>' : ""}
    </div>`;
      if (applyBtn)
        applyBtn.classList.add("hidden");
      return;
    }
    const dbState = preview.db_state || "unknown";
    const ghState = preview.github_state || "unknown";
    const wouldChange = !!preview.would_change;
    const checks = preview.checks || [];
    const allClear = preview.all_clear;
    const stateBlock = wouldChange ? `<div style="font-size:13px;margin-bottom:10px">
         <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
           <span>DB: <b style="color:var(--amber)">${_recEsc(dbState)}</b></span>
           <i class="ti ti-arrow-right" aria-hidden="true"></i>
           <span>GitHub truth: <b style="color:var(--green)">${_recEsc(ghState)}</b></span>
         </div>
         <div style="color:var(--text-muted);margin-top:4px">Apply will set the DB lifecycle to <b>${_recEsc(ghState)}</b>${preview.reason ? ` (${_recEsc(preview.reason)})` : ""}.</div>
       </div>` : `<div style="font-size:13px;margin-bottom:10px;color:var(--text-muted)">
         Lifecycle already matches GitHub (<b>${_recEsc(dbState)}</b>). ${allClear === false ? "Some post-sprint checks below are unresolved." : "Nothing to change."}
       </div>`;
    const checksBlock = checks.length ? `<div style="border-top:1px solid var(--border);padding-top:8px;margin-top:6px">
         <div style="font-size:12px;font-weight:600;color:var(--text-muted);text-transform:uppercase;letter-spacing:.04em;margin-bottom:4px">Post-sprint checks</div>
         ${checks.map(_recCheckRow).join("")}
       </div>` : "";
    body.innerHTML = stateBlock + checksBlock;
    if (applyBtn) {
      const actionable = wouldChange || allClear === false;
      applyBtn.classList.remove("hidden");
      applyBtn.disabled = !actionable;
      applyBtn.textContent = actionable ? "Apply" : "Nothing to apply";
    }
  }
  async function smgmtReconcileSprint(label) {
    const repo = typeof _smgmtRepo === "function" ? _smgmtRepo() : null;
    if (!repo)
      return;
    _recLabel = label;
    _recRemove();
    const bd = document.createElement("div");
    bd.id = "rec-backdrop";
    bd.style.cssText = "position:fixed;inset:0;background:rgba(0,0,0,.4);z-index:1000;display:flex;align-items:center;justify-content:center";
    bd.innerHTML = `
    <div id="rec-modal" role="dialog" aria-modal="true"
         style="background:var(--card);color:var(--text);width:min(520px,92vw);max-height:80vh;overflow:auto;border-radius:10px;box-shadow:0 12px 40px rgba(0,0,0,.25);padding:18px 20px">
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px">
        <h3 style="margin:0;font-size:15px">Reconcile ${_recEsc(_recDisplay(label))} against GitHub</h3>
        <button type="button" onclick="_recClose()" aria-label="Close"
                style="background:none;border:none;font-size:18px;cursor:pointer;color:var(--text-muted)">&times;</button>
      </div>
      <div id="rec-body" style="min-height:48px">
        <div style="display:flex;gap:8px;align-items:center;color:var(--text-muted);font-size:13px">
          <span class="nt-spinner" aria-hidden="true"></span> Checking GitHub (via mirror)\u2026
        </div>
      </div>
      <div id="rec-error" class="hidden" style="color:var(--red);font-size:13px;margin-top:8px"></div>
      <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:16px">
        <button type="button" class="rm-btn" onclick="_recClose()">Close</button>
        <button type="button" id="rec-apply-btn" class="rm-btn rm-btn-prim hidden" disabled
                onclick="_recApply()">Apply</button>
      </div>
    </div>`;
    bd.addEventListener("click", (e) => {
      if (e.target === bd)
        _recClose();
    });
    document.body.appendChild(bd);
    try {
      const res = await fetch(
        `/api/sprints/${encodeURIComponent(label)}/reconcile-preview?project=${encodeURIComponent(repo)}`
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }
      const preview = await res.json();
      if (_recLabel !== label)
        return;
      _recRender(preview);
    } catch (e) {
      const errEl = document.getElementById("rec-error");
      if (errEl) {
        errEl.textContent = "Failed to load preview: " + e.message;
        errEl.classList.remove("hidden");
      }
      const bodyEl = document.getElementById("rec-body");
      if (bodyEl)
        bodyEl.innerHTML = "";
    }
  }
  async function _recApply() {
    const repo = typeof _smgmtRepo === "function" ? _smgmtRepo() : null;
    const label = _recLabel;
    if (!repo || !label)
      return;
    const applyBtn = document.getElementById("rec-apply-btn");
    if (applyBtn) {
      applyBtn.disabled = true;
      applyBtn.textContent = "Applying\u2026";
    }
    try {
      const res = await fetch(`/api/sprints/${encodeURIComponent(label)}/reconcile`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project: repo, confirmed: true })
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }
      const result = await res.json();
      _recClose();
      const msg = result.updated ? `Reconciled ${_recDisplay(label)}: ${result.db_state_before} \u2192 ${result.db_state_after}` : `${_recDisplay(label)} already matches GitHub.`;
      if (typeof _smgmtShowToast === "function")
        _smgmtShowToast(msg);
      if (typeof globalThis._histResetLedgerCache === "function")
        globalThis._histResetLedgerCache();
      if (typeof loadSprintMgmt === "function")
        loadSprintMgmt().catch(() => {
        });
      if (typeof globalThis._histForceRefresh === "function") {
        try {
          globalThis._histForceRefresh();
        } catch (_) {
        }
      }
    } catch (e) {
      const errEl = document.getElementById("rec-error");
      if (errEl) {
        errEl.textContent = "Apply failed: " + e.message;
        errEl.classList.remove("hidden");
      }
      if (applyBtn) {
        applyBtn.disabled = false;
        applyBtn.textContent = "Apply";
      }
    }
  }

  // apps/dashboard/static/src/sprint-board/preflight-warnings.js
  function _pfBuildWarningsHtml(pfWarnings) {
    if (!pfWarnings)
      return "";
    const chips = [];
    const unestimated = pfWarnings.unestimated || [];
    const staleEstimates = pfWarnings.stale_estimates || [];
    const missingAc = pfWarnings.missing_ac || [];
    if (unestimated.length) {
      chips.push(`<span class="pf-warning-chip">${unestimated.length} not estimated: ${escHtml(unestimated.join(", "))}</span>`);
    }
    if (staleEstimates.length) {
      chips.push(`<span class="pf-warning-chip">${staleEstimates.length} stale estimate${staleEstimates.length > 1 ? "s" : ""}: ${escHtml(staleEstimates.join(", "))}</span>`);
    }
    if (missingAc.length) {
      chips.push(`<span class="pf-warning-chip">${missingAc.length} missing AC: ${escHtml(missingAc.join(", "))}</span>`);
    }
    if (!chips.length)
      return "";
    return `<div class="pf-warnings-section">
    <div class="pf-warnings-label">Warnings</div>
    <div class="pf-warning-chips">${chips.join("")}</div>
  </div>`;
  }
  function smgmtOpenPreflightWarnings(label) {
    const repo = _smgmtRepo();
    if (!repo)
      return;
    const backdrop = document.getElementById("pf-backdrop");
    const modal = document.getElementById("pf-modal");
    const titleEl = document.getElementById("pf-modal-title");
    const loading = document.getElementById("pf-loading");
    const content = document.getElementById("pf-content");
    const stepper = document.getElementById("pf-stepper");
    const footer = document.getElementById("pf-footer");
    const errEl = document.getElementById("pf-error");
    if (!backdrop || !modal)
      return;
    if (titleEl)
      titleEl.textContent = "Preflight Warnings";
    if (loading)
      loading.classList.remove("hidden");
    if (content) {
      content.innerHTML = "";
      content.classList.add("hidden");
    }
    if (stepper)
      stepper.classList.add("hidden");
    if (footer)
      footer.classList.add("hidden");
    if (errEl)
      errEl.classList.add("hidden");
    backdrop.classList.remove("hidden");
    modal.classList.remove("hidden");
    fetch(`/api/sprints/${encodeURIComponent(label)}/preflight?project=${encodeURIComponent(repo)}`).then((r) => {
      if (!r.ok)
        throw new Error(`${r.status}`);
      return r.json();
    }).then((data) => {
      if (loading)
        loading.classList.add("hidden");
      if (content) {
        const html = _pfBuildWarningsHtml(data.warnings);
        content.innerHTML = html || '<div class="pf-no-warnings">No warnings found.</div>';
        content.classList.remove("hidden");
      }
    }).catch((e) => {
      if (loading)
        loading.classList.add("hidden");
      if (errEl) {
        const msg = document.getElementById("pf-error-msg");
        if (msg)
          msg.textContent = `Failed to load: ${e.message}`;
        errEl.classList.remove("hidden");
      }
    });
  }
  function _pfClose() {
    const backdrop = document.getElementById("pf-backdrop");
    const modal = document.getElementById("pf-modal");
    if (backdrop)
      backdrop.classList.add("hidden");
    if (modal)
      modal.classList.add("hidden");
  }
  function _pfRetry() {
  }
  function _pfConfirm() {
  }
  function _pfBulkClose() {
    const overlay = document.getElementById("pf-bulk-overlay");
    if (overlay)
      overlay.classList.add("hidden");
  }

  // apps/dashboard/static/src/sprint-board/run-controls.js
  var _noop = () => {
  };
  var _noopStr = () => "";
  var _dispatchInFlight = /* @__PURE__ */ new Set();
  function smgmtRunBlockedToast() {
    if (typeof globalThis._smgmtShowToast === "function") {
      globalThis._smgmtShowToast("Another sprint is already running");
    }
  }
  async function smgmtRunSprint(label, opts) {
    if (!label)
      return;
    if (!(opts && opts.confirmed) && typeof globalThis.smgmtOpenDispatchSheet === "function" && !(globalThis.matchMedia && globalThis.matchMedia("(max-width:767px)").matches)) {
      globalThis.smgmtOpenDispatchSheet(label);
      return;
    }
    if (_dispatchInFlight.has(label)) {
      if (typeof globalThis._smgmtShowToast === "function") {
        globalThis._smgmtShowToast(`Dispatch already running for ${label}`);
      }
      return;
    }
    const repo = typeof globalThis._smgmtRepo === "function" ? globalThis._smgmtRepo() || "" : "";
    if (!repo) {
      if (typeof globalThis._smgmtShowToast === "function") {
        globalThis._smgmtShowToast("No project selected");
      }
      return;
    }
    _dispatchInFlight.add(label);
    _setRunBtnBusy(label, true);
    let res;
    try {
      res = await fetch(`/api/sprints/${encodeURIComponent(label)}/dispatch`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tickets: [], all: true, repo, started_by: "ui" })
      });
    } catch (e) {
      _dispatchInFlight.delete(label);
      _setRunBtnBusy(label, false);
      if (typeof globalThis._smgmtShowToast === "function") {
        globalThis._smgmtShowToast("Dispatch failed: " + e.message);
      }
      return;
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      _dispatchInFlight.delete(label);
      _setRunBtnBusy(label, false);
      const detail = typeof data.detail === "string" ? data.detail : data.detail ? JSON.stringify(data.detail) : "HTTP " + res.status;
      if (typeof globalThis._smgmtShowToast === "function") {
        globalThis._smgmtShowToast("Dispatch failed: " + detail);
      }
      return;
    }
    if (typeof globalThis._smgmtShowToast === "function") {
      const n = (data.tickets || []).length;
      globalThis._smgmtShowToast(
        `Dispatch started for ${label}` + (data.run_id ? ` (${data.run_id})` : "") + (n ? ` \xB7 ${n} ticket${n === 1 ? "" : "s"}` : "")
      );
    }
    setTimeout(() => {
      _dispatchInFlight.delete(label);
      _setRunBtnBusy(label, false);
    }, 8e3);
    if (typeof globalThis.loadSprintMgmt === "function") {
      try {
        await globalThis.loadSprintMgmt();
      } catch (_) {
      }
    }
  }
  function _setRunBtnBusy(label, busy) {
    try {
      const card = document.getElementById("smgmt-card-" + label);
      if (!card)
        return;
      const btn = card.querySelector(".smgmt-run-btn");
      if (!btn)
        return;
      if (busy) {
        btn.disabled = true;
        btn.classList.add("smgmt-run-btn--busy");
        btn.setAttribute("aria-busy", "true");
      } else {
        btn.disabled = false;
        btn.classList.remove("smgmt-run-btn--busy");
        btn.removeAttribute("aria-busy");
      }
    } catch (_) {
    }
  }
  var smgmtApproveSprint = _noop;
  var smgmtRejectSprint = _noop;
  var _pfOpen = _noop;
  var _pfReset = _noop;
  var _pfFetch = _noop;
  var _pfShowSuccess = _noop;
  var _pfUpdateConfirmBtn = _noop;
  var _pfBuildCycleHtml = _noopStr;
  var _pfBuildFlagsHtml = _noopStr;
  var _pfFlagShowSizePicker = _noop;
  var _pfFlagHidePicker = _noop;
  var _pfFlagAction = _noop;
  var _pfFlagReestimate = _noop;
  var _pfFlagAutoReestimate = _noop;
  var _pfApproveAll = _noop;
  var _pfReestimateAll = _noop;
  var _pfBuildDAGHtml = _noopStr;
  var _pfDrawDAGArrows = _noop;
  var _pfToggleTicket = _noop;
  var _pfGetSelectedTickets = () => [];
  var _pfComputeConflicts = () => [];
  var _pfBuildConflictsHtml = _noopStr;
  var _pfBuildOrderHtml = _noopStr;
  var _pfUpdateSections = _noop;
  var _pfShowError = _noop;
  var _pfStepperInit = _noop;
  var _pfStepState = _noop;
  var _pfStepperAnimate = _noop;
  var _pfStepperSummary = _noop;
  var smgmtKickoffRun = _noop;
  var smgmtKickoffRetry = _noop;

  // apps/dashboard/static/src/sprint-board/board-overlay.js
  var _smgmtBoardOverlayHasProgress = false;
  function _smgmtBoardLock2(message, opts) {
    _smgmtMoveLock = true;
    _smgmtArStopTicker();
    const overlay = document.getElementById("smgmt-move-overlay");
    const msgEl = document.getElementById("smgmt-move-overlay-msg");
    const paHost = document.getElementById("smgmt-op-pa-host");
    const progWrap = document.getElementById("smgmt-op-progress-wrap");
    const logEl = document.getElementById("smgmt-op-log");
    const text = message || "Moving\u2026";
    if (msgEl)
      msgEl.textContent = text;
    if (overlay) {
      overlay.setAttribute("aria-label", text.replace(/…$/, "") + ", please wait");
      overlay.classList.add("active");
    }
    const showProgress = !!(opts && opts.progress);
    _smgmtBoardOverlayHasProgress = showProgress;
    if (progWrap)
      progWrap.hidden = true;
    if (logEl) {
      logEl.hidden = true;
      if (opts && opts.clearLog)
        logEl.innerHTML = "";
    }
    if (paHost) {
      paHost.hidden = !showProgress;
      if (showProgress) {
        mountProgressActivity2(paHost, {
          status: "running",
          mode: "bar",
          done: 0,
          total: (opts && opts.total) != null ? opts.total : 1,
          current: text,
          log_tail: []
        }, {
          id: BOARD_OVERLAY_PA_ID
        });
      } else {
        unmountProgressActivity2(paHost);
      }
    }
    if (showProgress && opts.total != null) {
      _smgmtBoardProgress2(0, opts.total);
    } else if (!showProgress) {
      _smgmtBoardProgress2(0, 1);
    }
    if (opts && opts.showDone) {
      const doneEl = document.getElementById("smgmt-op-done");
      if (doneEl) {
        doneEl.hidden = false;
        doneEl.style.cssText = "margin-top:12px;text-align:center";
        doneEl.innerHTML = '<button type="button" class="btn-primary" id="smgmt-op-done-btn" disabled>Done</button>';
      }
    }
  }
  function _smgmtBoardProgress2(done, total) {
    if (_smgmtBoardOverlayHasProgress) {
      const d = Number(done || 0);
      const t = Number(total || 0);
      patchProgressActivity("smgmt-op-pa-host", {
        done: d,
        total: t,
        mode: "bar",
        status: "running",
        current: t > 0 ? `${d} of ${t}` : ""
      }, { id: BOARD_OVERLAY_PA_ID });
      return;
    }
    const fill = document.getElementById("smgmt-op-progress-fill");
    const pctEl = document.getElementById("smgmt-op-progress-pct");
    const pct = total > 0 ? Math.round(done / total * 100) : 0;
    if (fill)
      fill.style.width = pct + "%";
    if (pctEl)
      pctEl.textContent = pct + "%";
  }
  function _smgmtBoardLog2(line, kind) {
    if (_smgmtBoardOverlayHasProgress) {
      const mappedType = kind === "ok" ? "success" : kind === "err" ? "fail" : kind === "step" ? "dispatch" : "dispatch";
      appendProgressActivityLog2("smgmt-op-pa-host", line, mappedType, { id: BOARD_OVERLAY_PA_ID });
      return;
    }
    const logEl = document.getElementById("smgmt-op-log");
    if (!logEl)
      return;
    const row = document.createElement("div");
    row.className = "smgmt-op-log-line" + (kind ? ` smgmt-op-log-line--${kind}` : "");
    row.textContent = line;
    logEl.appendChild(row);
    logEl.scrollTop = logEl.scrollHeight;
  }
  function _smgmtBoardUnlock() {
    _smgmtMoveLock = false;
    _smgmtBoardOverlayHasProgress = false;
    const overlay = document.getElementById("smgmt-move-overlay");
    if (overlay)
      overlay.classList.remove("active");
    const paHost = document.getElementById("smgmt-op-pa-host");
    if (paHost) {
      unmountProgressActivity2(paHost);
      paHost.hidden = true;
    }
    const progWrap = document.getElementById("smgmt-op-progress-wrap");
    const logEl = document.getElementById("smgmt-op-log");
    if (progWrap)
      progWrap.hidden = true;
    if (logEl) {
      logEl.hidden = true;
      logEl.innerHTML = "";
    }
    const doneEl = document.getElementById("smgmt-op-done");
    if (doneEl) {
      doneEl.hidden = true;
      doneEl.innerHTML = "";
    }
    const errEl = document.getElementById("smgmt-op-error");
    if (errEl) {
      errEl.hidden = true;
      errEl.textContent = "";
    }
    const spinner = document.getElementById("smgmt-move-spinner");
    if (spinner)
      spinner.style.display = "";
    _smgmtBoardProgress2(0, 1);
    if (_arInterval > 0)
      _smgmtArStartTicker();
  }
  function _smgmtBoardFinish2(opts) {
    opts = opts || {};
    const ok = opts.ok !== false;
    const message = opts.message || (ok ? "Done." : "Stopped.");
    const onDone = opts.onDone;
    _smgmtArStopTicker();
    const spinner = document.getElementById("smgmt-move-spinner");
    if (spinner)
      spinner.style.display = "none";
    const overlay = document.getElementById("smgmt-move-overlay");
    if (overlay)
      overlay.setAttribute("aria-busy", "false");
    if (_smgmtBoardOverlayHasProgress) {
      patchProgressActivity(
        "smgmt-op-pa-host",
        { status: ok ? "done" : "failed", current: message },
        { id: BOARD_OVERLAY_PA_ID }
      );
    }
    const msgEl = document.getElementById("smgmt-move-overlay-msg");
    const errEl = document.getElementById("smgmt-op-error");
    if (ok) {
      if (msgEl)
        msgEl.textContent = message;
      if (errEl) {
        errEl.hidden = true;
        errEl.textContent = "";
      }
    } else {
      if (errEl) {
        errEl.textContent = message;
        errEl.hidden = false;
        errEl.style.cssText = "color:var(--red);font-size:13px;margin-top:10px;text-align:left;white-space:pre-wrap;max-height:160px;overflow:auto";
      }
    }
    const doneEl = document.getElementById("smgmt-op-done");
    if (doneEl) {
      doneEl.hidden = false;
      doneEl.style.cssText = "margin-top:12px;text-align:center";
      let btn = document.getElementById("smgmt-op-done-btn");
      if (!btn) {
        doneEl.innerHTML = '<button type="button" class="btn-primary" id="smgmt-op-done-btn">Done</button>';
        btn = document.getElementById("smgmt-op-done-btn");
      }
      if (btn) {
        btn.disabled = false;
        btn.onclick = () => {
          _smgmtBoardUnlock();
          if (typeof onDone === "function") {
            try {
              onDone();
            } catch (_) {
            }
          }
        };
      }
    }
  }
  function _smgmtBoardHalt(message, onDone) {
    _smgmtBoardFinish2({ ok: false, message, onDone });
  }

  // apps/dashboard/static/src/run/autopilot-banner.js
  var TOKEN_KEY2 = "commander_api_token";
  var _esc = (s) => String(s == null ? "" : s).replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]
  );
  function sprintNumber(label) {
    const m = /(\d+(?:\.\d+)?)$/.exec(label || "");
    return m ? m[1] : String(label || "");
  }
  function hhmm2(iso) {
    const d = new Date(iso);
    if (!iso || Number.isNaN(d.getTime()))
      return "";
    return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
  }
  function bannerHtml(ap, project = "") {
    if (!ap)
      return "";
    const pos = ap.position || {};
    const stopping = ap.status === "stopping";
    const paused = ap.status === "paused";
    const parts = [`<span data-ref="ap.banner.queue">${_esc(project ? project + " queue" : "Queue")} \xB7 sprint ${_esc(pos.x)} of ${_esc(pos.y)}</span>`];
    if (ap.last_merge && ap.last_merge.sprint) {
      const at = hhmm2(ap.last_merge.at);
      parts.push(`<span data-ref="ap.banner.last-merge">Sprint ${_esc(sprintNumber(ap.last_merge.sprint))} merged into develop${at ? " " + _esc(at) : ""}</span>`);
    }
    const stop = hhmm2(ap.stop_at);
    if (stop)
      parts.push(`<span data-ref="ap.banner.stop-time">stops starting new work at ${_esc(stop)}</span>`);
    const n = Number(ap.repairs) || 0;
    parts.push(`<span data-ref="ap.banner.repairs">${n} repair${n === 1 ? "" : "s"} so far</span>`);
    if (stopping)
      parts.push(`<b data-ref="ap.banner.stopping">stopping after current step</b>`);
    else if (paused)
      parts.push(`<b data-ref="ap.banner.paused">paused</b>`);
    const btn = (action, text, extra = "") => `<button class="btn sm ap-bn-btn" type="button" data-action="${action}" data-id="${_esc(ap.autopilot_id)}"${stopping ? " disabled" : ""}${extra}>${text}</button>`;
    return `<div class="ap-banner" data-ref="ap.banner" data-status="${_esc(ap.status || "running")}" style="background:#1E1B4B;color:#E0E7FF;padding:12px 32px;display:flex;align-items:center;gap:14px;flex-wrap:wrap"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#C7D2FE" stroke-width="2" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg><b style="color:#fff">Autopilot</b>` + parts.join('<span style="opacity:.6">\xB7</span>') + `<div style="margin-left:auto;display:flex;gap:8px"><a class="btn sm" href="/autopilot/${encodeURIComponent(ap.autopilot_id)}" data-ref="ap.banner.open">Open night</a>` + btn(paused ? "resume" : "pause", paused ? "Resume" : "Pause") + btn("stop", "Stop") + `</div></div>`;
  }
  var KIND_TEXT = {
    quarantine: "quarantined failing tests",
    revert: "reverted a culprit merge",
    park: "parked the ticket",
    fixer: "applied a small fix",
    retry: "retried the ticket",
    infra: "retried after an infrastructure error",
    gate: "re-ran a flaky gate",
    rebase: "rebased the branch"
  };
  function repairText(a) {
    const d = a.detail || {};
    if (d.text)
      return String(d.text);
    const base = KIND_TEXT[a.kind] || String(a.kind || "repaired");
    const ids = Array.isArray(d.ids) && d.ids.length ? ` (${d.ids.length})` : "";
    return `Autopilot ${base}${ids}`;
  }
  function repairRowHtml(a) {
    const link = (a.evidence_links || [])[0];
    const href = link && typeof link === "object" ? link.url || link.href : link;
    const undone = !!a.undone_at;
    return `<div class="ap-repair" data-ref="ap.inline-repair" data-id="${_esc(a.id)}" data-kind="${_esc(a.kind)}" style="margin-top:6px;display:flex;align-items:center;gap:8px;font-size:12px;background:#EEF2FF;border:1px solid #C7D2FE;color:#3730A3;border-radius:6px;padding:5px 8px"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.6 2.6-2.4-.6-.6-2.4z"/></svg><span style="flex:1">${_esc(repairText(a))}${undone ? " \xB7 undone" : ""}</span>` + (href ? `<a href="${_esc(href)}" target="_blank" rel="noopener" data-ref="ap.inline-repair.proof">proof</a>` : "") + (a.undoable && !undone ? `<a href="#" class="ap-undo" data-ref="ap.inline-repair.undo" data-action-id="${_esc(a.id)}">undo</a>` : "") + `</div>`;
  }
  function repairsFor(actions, { project, sprint, ticket = null }) {
    return (actions || []).filter((a) => (project === void 0 || !a.project || a.project === project) && (!a.sprint || a.sprint === sprint) && (ticket === null ? a.ticket == null : Number(a.ticket) === Number(ticket)));
  }
  var repairsHtml = (list) => (list || []).map(repairRowHtml).join("");
  var _s = { ap: null, project: "", actions: [], key: null, repaint: null, error: "" };
  function getActions() {
    return _s.actions;
  }
  function onRepairsChange(fn) {
    _s.repaint = fn;
  }
  function _token() {
    try {
      return globalThis.localStorage.getItem(TOKEN_KEY2) || "";
    } catch (_) {
      return "";
    }
  }
  async function _post(url, f = globalThis.fetch) {
    const headers = _token() ? { Authorization: "Bearer " + _token() } : {};
    const r = await f(url, { method: "POST", headers });
    if (!r.ok) {
      let msg = `HTTP ${r.status}`;
      try {
        const j = await r.json();
        if (j && j.detail)
          msg = String(j.detail);
      } catch (_) {
      }
      throw new Error(msg);
    }
    return r;
  }
  function _paint() {
    const m = typeof document !== "undefined" ? document.getElementById("ap-banner-mount") : null;
    if (!m)
      return;
    m.innerHTML = bannerHtml(_s.ap, _s.project) + (_s.error ? `<div role="alert" style="padding:6px 32px;color:var(--red);font-size:12px">${_esc(_s.error)}</div>` : "");
  }
  async function _loadActions(id, f) {
    try {
      const r = await f(`/api/autopilot/${encodeURIComponent(id)}/actions?limit=500`);
      if (r.ok)
        _s.actions = (await r.json()).actions || [];
    } catch (_) {
    }
    if (_s.repaint)
      _s.repaint();
  }
  function apBannerUpdate(st, f = globalThis.fetch) {
    const p = (st && st.projects || [])[0];
    const ap = p && p.autopilot || null;
    _s.ap = ap;
    _s.project = p && (p.name || p.project || "") || "";
    if (_s.project.indexOf("/") >= 0)
      _s.project = _s.project.split("/").pop();
    _paint();
    const key = ap ? `${ap.autopilot_id}:${ap.repairs}` : null;
    if (key !== _s.key) {
      _s.key = key;
      if (ap)
        _loadActions(ap.autopilot_id, f);
      else if (_s.actions.length) {
        _s.actions = [];
        if (_s.repaint)
          _s.repaint();
      }
    }
  }
  async function apBannerAction(action, id, f = globalThis.fetch, confirmFn = globalThis.confirm) {
    if (action === "stop" && confirmFn && !confirmFn("Finish the current step, then stop?"))
      return false;
    _s.error = "";
    try {
      await _post(`/api/autopilot/${encodeURIComponent(id)}/${action}`, f);
      if (action === "stop" && _s.ap)
        _s.ap = { ..._s.ap, status: "stopping" };
      else if (_s.ap)
        _s.ap = { ..._s.ap, status: action === "pause" ? "paused" : "running" };
    } catch (e) {
      _s.error = `Could not ${action}: ${e.message}`;
    }
    _paint();
    const cs = globalThis.commanderStatus;
    if (cs && cs.refresh)
      cs.refresh();
    return true;
  }
  async function apUndo(actionId, f = globalThis.fetch) {
    try {
      await _post(`/api/repairs/${encodeURIComponent(actionId)}/undo`, f);
      const a = _s.actions.find((x) => String(x.id) === String(actionId));
      if (a)
        a.undone_at = (/* @__PURE__ */ new Date()).toISOString();
    } catch (e) {
      _s.error = `Could not undo: ${e.message}`;
      _paint();
    }
    if (_s.repaint)
      _s.repaint();
  }
  function apBannerInit(doc = globalThis.document) {
    if (!doc || doc.__apBannerInit)
      return;
    doc.__apBannerInit = true;
    doc.addEventListener("click", (e) => {
      const b = e.target.closest && e.target.closest(".ap-bn-btn");
      if (b && !b.disabled)
        return void apBannerAction(b.dataset.action, b.dataset.id);
      const u = e.target.closest && e.target.closest(".ap-undo");
      if (u) {
        e.preventDefault();
        apUndo(u.dataset.actionId);
      }
    });
    const cs = globalThis.commanderStatus;
    if (cs && cs.subscribe)
      cs.subscribe((st) => apBannerUpdate(st));
  }

  // apps/dashboard/static/src/run/run-first-paint.js
  function runLoadState(poller = globalThis.commanderStatus) {
    if (!poller || typeof poller.getLatest !== "function")
      return "ready";
    if (poller.getLatest())
      return "ready";
    if (typeof poller.getError === "function" && poller.getError())
      return "error";
    return "loading";
  }
  var BAR = (w, h = 12) => `<span class="run-skel" style="display:inline-block;width:${w};height:${h}px;border-radius:6px;background:var(--surface-2,#eee)"></span>`;
  function runHeaderSkeletonHtml() {
    return `<section class="card run-hdr run-skeleton" data-ref="run.header.skeleton" aria-busy="true" style="min-height:112px"><div class="run-hdr-top">${BAR("72px", 22)}${BAR("140px", 22)}</div><div class="run-hdr-barrow">${BAR("100%", 10)}</div><div class="run-hdr-counters">${BAR("260px")}</div></section>`;
  }
  function runTicketsSkeletonHtml(rows = 4) {
    const row = `<div class="row" style="padding:12px 16px;min-height:40px">${BAR("60%", 14)}</div>`;
    return `<section class="card run-skeleton" data-ref="run.tickets.skeleton" aria-busy="true" style="background:var(--surface);border:1px solid var(--border);border-radius:10px"><div style="padding:12px 16px;min-height:40px">${BAR("80px", 16)}</div>${row.repeat(rows)}</section>`;
  }
  function runErrorHtml() {
    return `<section class="card run-load-error" data-ref="run.load-error" role="alert" style="padding:16px">Could not load the run. <button class="btn sm run-retry-load" type="button">Retry</button></section>`;
  }
  function runPlaceholderHtml(state, kind) {
    if (state === "ready")
      return null;
    if (state === "error")
      return kind === "header" ? runErrorHtml() : "";
    return kind === "header" ? runHeaderSkeletonHtml() : runTicketsSkeletonHtml();
  }
  var BASELINE_RECORD_URL = "https://github.com/zealchaiwut/commander/blob/develop/docs/features/sprint-manager.md";
  function baselineChipHtml(status) {
    if (!status || status.exists !== false)
      return "";
    return `<a class="chip run-baseline-chip" data-ref="running.baseline.chip" href="${BASELINE_RECORD_URL}" target="_blank" rel="noopener" style="background:var(--amber-bg,rgba(245,158,11,.18));color:var(--amber,#d97706);text-decoration:none">No test baseline: record one</a>`;
  }
  function runIdleSkeletonHtml() {
    return `<section class="card run-skeleton" data-ref="run.idle.skeleton" aria-busy="true" style="padding:16px;display:grid;gap:10px;background:var(--surface);border:1px solid var(--border);border-radius:10px">${BAR("160px", 16)}${BAR("70%")}${BAR("120px", 28)}</section>`;
  }

  // apps/dashboard/static/src/run/activity-feed.js
  var _esc2 = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  var EDIT_TOOLS = /* @__PURE__ */ new Set(["Edit", "Write", "MultiEdit", "NotebookEdit"]);
  var HIDDEN_TYPES = /* @__PURE__ */ new Set(["system", "tool_progress", "thinking"]);
  var HIDDEN_NAMES = /* @__PURE__ */ new Set(["thinking_tokens", "tool_progress", "task_started", "task_updated", "background_tasks_changed"]);
  var HIDDEN_LINE_RE = /^(?:\S+\s+)?\[(?:system|thinking|tool_progress|[a-z_]+)\]\s*([a-z_]*)/i;
  var MAX = 140;
  function _hiddenEvent(ev) {
    return HIDDEN_TYPES.has(ev.type) || HIDDEN_NAMES.has(ev.type) || HIDDEN_NAMES.has(ev.subtype);
  }
  function fmtTime(ts) {
    if (ts == null || ts === "")
      return "";
    return fmtClock(typeof ts === "number" && ts < 1e12 ? ts * 1e3 : ts);
  }
  var _clip = (s, n = MAX) => s.length > n ? s.slice(0, n - 1) + "\u2026" : s;
  function firstSentence(text) {
    const line = (String(text || "").split(/\r?\n/).find((l) => l.trim()) || "").trim();
    const m = /^(.*?[.!?])(\s|$)/.exec(line);
    return _clip(m ? m[1] : line);
  }
  function _envTs(line) {
    const s = String(line == null ? "" : line).trim();
    if (s[0] !== "{")
      return "";
    try {
      const o = JSON.parse(s);
      if (o && typeof o.raw === "string")
        return o.ts || o.timestamp || "";
    } catch (_) {
    }
    return "";
  }
  function _unwrap2(line) {
    const s = String(line == null ? "" : line).trim();
    if (s[0] !== "{")
      return s;
    try {
      const o = JSON.parse(s);
      if (o && typeof o.raw === "string")
        return o.raw.trim();
    } catch (_) {
    }
    return s;
  }
  function testCounts(passed, failed) {
    const parts = [];
    if (failed)
      parts.push(`${failed[1]} failed`);
    if (passed)
      parts.push(`${passed[1]} passed`);
    return parts.join(", ");
  }
  var _isTestCmd = (cmd) => /\b(pytest|py\.test|npm (run )?test|node --test|jest|vitest)\b/.test(String(cmd || ""));
  function summarizeResult(content, isError) {
    const text = Array.isArray(content) ? content.map((c) => c && c.text || "").join("\n") : String(content == null ? "" : content);
    const passed = /(\d+)\s+passed/.exec(text);
    const failed = /(\d+)\s+failed/.exec(text);
    if (passed || failed)
      return testCounts(passed, failed);
    const last = text.trim().split(/\r?\n/).filter((l) => l.trim()).pop() || "";
    if (last)
      return _clip(last.trim(), 80);
    return isError ? "error" : "ok";
  }
  function _cmdName(cmd) {
    const first = String(cmd || "").trim().split(/\r?\n/)[0];
    return _clip(first, 60);
  }
  function parseFeed(input) {
    const lines = Array.isArray(input) ? input : String(input == null ? "" : input).split(/\r?\n/);
    const rows = [];
    const pending = /* @__PURE__ */ new Map();
    let editRow = null, editFiles = null;
    let curTs = "";
    const push = (row, noCollapse) => {
      editRow = null;
      const t = fmtTime(curTs);
      if (t)
        row.time = t;
      const prev = rows[rows.length - 1];
      if (!noCollapse && prev && prev.kind === row.kind && prev.text === row.text)
        return prev;
      rows.push(row);
      return row;
    };
    for (const line of lines) {
      const s = _unwrap2(line);
      if (!s)
        continue;
      curTs = _envTs(line);
      let ev;
      try {
        ev = JSON.parse(s);
      } catch (_) {
        ev = null;
      }
      if (!ev || typeof ev !== "object") {
        const hm = HIDDEN_LINE_RE.exec(s);
        if (hm && (/^\S*\[(system|thinking|tool_progress)\]/i.test(s) || HIDDEN_NAMES.has(hm[1])))
          continue;
        push({ kind: "text", text: _clip(s) });
        continue;
      }
      if (_hiddenEvent(ev))
        continue;
      curTs = ev.timestamp || ev.ts || curTs;
      if (ev.type === "assistant" && ev.message && Array.isArray(ev.message.content)) {
        for (const b of ev.message.content) {
          if (!b || HIDDEN_TYPES.has(b.type))
            continue;
          if (b.type === "text" && b.text && b.text.trim()) {
            push({ kind: "message", text: firstSentence(b.text) });
          } else if (b.type === "tool_use") {
            const input2 = b.input || {};
            if (b.name === "Read") {
              push({ kind: "read", text: `Read ${input2.file_path || input2.path || ""}`.trim() });
            } else if (EDIT_TOOLS.has(b.name)) {
              const f = input2.file_path || input2.notebook_path || "";
              if (editRow)
                editFiles.add(f);
              else {
                editFiles = /* @__PURE__ */ new Set([f]);
                editRow = rows[rows.push({ kind: "edit", text: "" }) - 1];
              }
              editRow.text = `Edited ${editFiles.size} file${editFiles.size === 1 ? "" : "s"}`;
            } else if (b.name === "Bash") {
              const row = push({ kind: "ran", text: `Ran ${_cmdName(input2.command)}` }, true);
              if (b.id)
                pending.set(b.id, { row, base: row.text, test: _isTestCmd(input2.command) });
            } else {
              push({ kind: "ran", text: `Used ${b.name || "tool"}` });
            }
          }
        }
      } else if (ev.type === "user" && ev.message && Array.isArray(ev.message.content)) {
        for (const b of ev.message.content) {
          if (!b || b.type !== "tool_result")
            continue;
          const p = pending.get(b.tool_use_id);
          if (p) {
            const sum = summarizeResult(b.content, b.is_error);
            p.row.text = p.test && /passed|failed/.test(sum) ? `Ran tests: ${sum}` : `${p.base} \u2192 ${sum}`;
            if (b.is_error)
              p.row.error = true;
            pending.delete(b.tool_use_id);
          } else if (b.is_error) {
            push({ kind: "error", text: _clip(summarizeResult(b.content, true)), error: true });
          }
        }
      } else if (ev.type === "result" && ev.is_error) {
        push({ kind: "error", text: _clip(String(ev.result || ev.subtype || "error")), error: true });
      } else if (ev.type === "error") {
        const m = ev.error && ev.error.message ? ev.error.message : ev.message || "error";
        push({ kind: "error", text: _clip(String(m)), error: true });
      }
    }
    return rows;
  }
  function hasStreamJson(text) {
    return String(text || "").split(/\r?\n/).some((l) => {
      const s = _unwrap2(l);
      if (s[0] !== "{")
        return false;
      try {
        const o = JSON.parse(s);
        return !!(o && typeof o.type === "string");
      } catch (_) {
        return false;
      }
    });
  }
  function feedRowsHtml(rows) {
    if (!rows.length)
      return `<div class="af-empty">No activity yet</div>`;
    return rows.map((r) => `<div class="af-row af-${_esc2(r.kind)}${r.error ? " af-error" : ""}"${r.error ? ' style="color:var(--red,#b42318)"' : ""}>${r.time ? `<span class="af-time" style="color:var(--text-sub);margin-right:8px">${_esc2(r.time)}</span>` : ""}${_esc2(r.text)}</div>`).join("");
  }
  function feedBodyHtml(text, raw) {
    return raw ? _esc2(text) : feedRowsHtml(parseFeed(text));
  }
  function feedToggleHtml(raw) {
    return `<button type="button" class="btn sm af-toggle" aria-pressed="${raw ? "true" : "false"}">${raw ? "Feed" : "Raw"}</button>`;
  }
  var _raw = false;
  function isRaw() {
    return _raw;
  }
  function feedInit(doc, rerender) {
    if (!doc || doc.__activityFeedInit)
      return;
    doc.__activityFeedInit = true;
    doc.addEventListener("click", (e) => {
      const t = e.target && e.target.closest && e.target.closest(".af-toggle");
      if (!t)
        return;
      _raw = !_raw;
      if (typeof rerender === "function")
        rerender();
    });
  }

  // apps/dashboard/static/src/sprint-board/failure-drawer.js
  var _esc3 = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  var STEPS = ["coder", "tester"];
  function retryTargetLabel(label) {
    const m = /^(sprint-\d+)(?:\.(\d+))?$/.exec(label || "");
    if (!m)
      return "";
    return `${m[1]}.${m[2] ? Number(m[2]) + 1 : 1}`;
  }
  function modeToApi(mode) {
    return mode === "tester" ? "step" : "ticket";
  }
  function buildRetryBody(project, issue, mode, note) {
    const body = { project, tickets: [Number(issue)], mode: modeToApi(mode) };
    const n = (note || "").trim();
    if (n)
      body.note = n;
    return body;
  }
  function deriveSteps(outcomes, issue) {
    const mine = (outcomes || []).filter((o) => Number(o.issue) === Number(issue));
    return STEPS.map((name) => {
      const o = mine.filter((x) => x.step === name).pop();
      if (!o)
        return { name, state: "pending", duration: null };
      return { name, state: o.ok ? "ok" : "failed", duration: o.duration_s };
    });
  }
  var KNOWN_CATEGORIES = [
    "coder-no-test-edits",
    "tests_failed",
    "design_docs_missing",
    "baseline_regression",
    "merge_conflict",
    "timeout",
    "lint_failed"
  ];
  function parseFailure(reason, log) {
    const text = `${reason || ""}
${log || ""}`;
    const chips = [];
    const add = (c) => {
      if (c && !chips.includes(c))
        chips.push(c);
    };
    for (const m of text.matchAll(/\bgate[:= ]+["']?([\w-]+)/gi))
      add(m[1]);
    for (const c of KNOWN_CATEGORIES)
      if (text.includes(c))
        add(c);
    const items = [];
    for (const m of text.matchAll(/(?:FAILED\s+)?((?:[\w./-]+\.py)::[\w:.\[\]-]+)/g)) {
      if (!items.includes(m[1]))
        items.push(m[1]);
    }
    return { chips, items };
  }
  function failedAtStep(steps, chips) {
    const f = (steps || []).find((s) => s.state === "failed");
    if (f)
      return f.name;
    if ((chips || []).some((c) => /^coder/.test(c)))
      return "coder";
    return "tester";
  }
  async function _errMsg(r) {
    let msg = `HTTP ${r.status}`;
    try {
      const j = await r.json();
      if (j && j.detail) {
        msg = typeof j.detail === "string" ? j.detail : j.detail.error || msg;
      }
    } catch (_) {
    }
    return msg;
  }
  var _dur = (s) => {
    const n = Number(s);
    if (s == null || !Number.isFinite(n))
      return "";
    return n < 60 ? `${Math.round(n)}s` : `${Math.floor(n / 60)}m ${Math.round(n % 60)}s`;
  };
  function drawerHtml(st) {
    const sel = st.mode || "tester";
    const { chips, items } = parseFailure(st.reason, st.log);
    const failedAt = failedAtStep(st.steps, chips);
    const stepsHtml = st.steps ? `<div><div class="fd-h">STEPS</div>${st.steps.map((s) => {
      const icon = s.state === "ok" ? "\u2713" : s.state === "failed" ? "\u2715" : "\xB7";
      const txt = s.state === "pending" ? "skipped" : s.state === "ok" ? "done" : "failed";
      return `<div class="fd-step fd-${s.state}"><span class="fd-ico">${icon}</span><b>${_esc3(s.name)}</b><span>${_esc3(txt)}${s.duration != null ? " \xB7 " + _esc3(_dur(s.duration)) : ""}</span><a class="fd-steplog" href="#" data-fd-log="${_esc3(st.issue)}">log</a></div>`;
    }).join("")}</div>` : '<div class="fd-empty fd-nosteps">No run record was kept for this ticket.</div>';
    const chipsHtml = chips.length ? `<div class="fd-chips">${chips.map((c) => `<span class="fd-chip">${_esc3(c)}</span>`).join("")}</div>` : "";
    const itemsHtml = items.length ? `<ul class="fd-items mono">${items.map((i) => `<li>${_esc3(i)}</li>`).join("")}</ul>` : "";
    const prose = st.reason ? `<details class="fd-agent-output"><summary>Agent output</summary><div class="fd-reason">${_esc3(st.reason)}</div></details>` : "";
    const reason = chipsHtml || itemsHtml || prose ? `${chipsHtml}${itemsHtml}${prose}` : '<div class="fd-empty">No failure reason recorded.</div>';
    const logLink = `<a class="fd-openlog" href="#" data-fd-log="${_esc3(st.issue)}">Open full log</a>`;
    const log = st.log ? `<div class="fd-log-wrap"><div class="af-bar">${feedToggleHtml(isRaw())}</div><pre class="fd-log">${feedBodyHtml(st.log, isRaw())}</pre></div>` : '<div class="fd-empty">No log excerpt available.</div>';
    const noDetails = !st.steps && !chipsHtml && !itemsHtml && !prose && !st.log;
    const detailsHtml = noDetails ? '<div class="fd-empty" data-ref="history.failure-empty">No run record was kept for this ticket, and no failure details were recorded.</div>' : `${stepsHtml}
    <div><div class="fd-h">WHY IT FAILED</div>${reason}${logLink}${log}</div>`;
    const target = retryTargetLabel(st.sprint);
    const dis = st.pending ? " disabled" : "";
    const err = st.error ? `<div class="fd-error" role="alert">${_esc3(st.error)}</div>` : "";
    const ok = st.done ? `<div class="fd-ok" role="status">${_esc3(st.done)}</div>` : "";
    const editor = st.editing ? `<div class="fd-spec"><textarea class="fd-spec-text" aria-label="Ticket spec" rows="10"${dis}>${_esc3(st.spec || "")}</textarea><div class="fd-spec-btns"><button type="button" class="btn pri fd-spec-save"${dis}>Save &amp; retry</button><button type="button" class="btn fd-spec-cancel"${dis}>Cancel</button></div></div>` : "";
    return `<aside data-ref="history.failure-drawer" class="fd-drawer" aria-label="Failure details for #${_esc3(st.issue)}">
  <div class="fd-head"><span class="mono">#${_esc3(st.issue)}</span><span>\xB7 ${_esc3(st.sprint)}</span><span class="fd-failedat">Failed at ${_esc3(failedAt)}</span><button type="button" class="btn sm fd-close" aria-label="Close details">\u2715</button>
    <h2>${_esc3(st.title || "")}</h2></div>
  <div class="fd-body">
    ${detailsHtml}
    <fieldset data-ref="history.retry-mode" class="fd-mode"><legend class="fd-h">RETRY AS</legend>
      <label><input type="radio" name="fd-mode" value="tester"${sel === "tester" ? " checked" : ""}${dis}><span class="fd-opt"><b class="fd-label">Tester step only</b><small class="fd-desc">Re-run just the tester on the existing code.</small></span></label>
      <label><input type="radio" name="fd-mode" value="whole"${sel === "whole" ? " checked" : ""}${dis}><span class="fd-opt"><b class="fd-label">Whole ticket</b><small class="fd-desc">Re-run coder and tester from scratch.</small></span></label>
      <textarea class="fd-note" aria-label="Note for the agent (optional)" placeholder="Optional note for the agent" rows="2"${dis}>${_esc3(st.note || "")}</textarea>
    </fieldset>
    <button type="button" class="btn pri fd-retry"${dis}>Retry in ${_esc3(target ? target.replace(/^sprint-/, "Sprint ") : "next sprint")}</button>
    ${editor}${err}${ok}
  </div>
  <div data-ref="history.retry-actions" class="fd-actions">
    <div class="fd-row"><button type="button" class="btn fd-edit"${dis}>Edit spec &amp; retry</button><button type="button" class="btn fd-backlog"${dis}>Move to backlog</button></div>
    <div class="fd-helper">${_esc3(target ? target.replace(/^sprint-/, "Sprint ") : "The next sprint")} is created for this retry and starts when you dispatch it.</div>
  </div>
</aside>`;
  }
  var _st = { open: false };
  var _doc = null;
  var _fetch = null;
  function _root() {
    let el = _doc.getElementById("fd-root");
    if (!el) {
      el = _doc.createElement("div");
      el.id = "fd-root";
      _doc.body.appendChild(el);
    }
    return el;
  }
  globalThis.__fdRepaint = () => {
    if (_st.open && _doc)
      _paint2();
  };
  function _paint2() {
    const root2 = _root();
    if (!_st.open) {
      root2.innerHTML = "";
      return;
    }
    const note = root2.querySelector(".fd-note");
    if (note)
      _st.note = note.value;
    const spec = root2.querySelector(".fd-spec-text");
    if (spec)
      _st.spec = spec.value;
    root2.innerHTML = drawerHtml(_st);
  }
  function closeFailureDrawer() {
    _st.open = false;
    if (_doc)
      _paint2();
  }
  async function _json(url) {
    const r = await _fetch(url);
    if (!r.ok)
      throw new Error(await _errMsg(r));
    return r.json();
  }
  async function openFailureDrawer({ issue, sprint, project, title, reason, showLog }, f, doc) {
    _fetch = f || _fetch || globalThis.fetch.bind(globalThis);
    _doc = doc || _doc || globalThis.document;
    Object.keys(_st).forEach((k) => delete _st[k]);
    Object.assign(_st, {
      open: true,
      issue: Number(issue),
      sprint,
      project,
      title: title || "",
      reason: reason || "",
      mode: "tester",
      note: "",
      steps: null,
      log: "",
      showLog: !!showLog
    });
    _paint2();
    const q = `project=${encodeURIComponent(project)}`;
    const mine = _st.issue;
    const [runs, log] = await Promise.allSettled([
      _json(`/api/sprints/${encodeURIComponent(sprint)}/runs?${q}`),
      _json(`/api/sprints/${encodeURIComponent(sprint)}/issue/${mine}/log?${q}&tail_lines=${showLog ? 500 : 40}`)
    ]);
    if (!_st.open || _st.issue !== mine)
      return;
    if (log.status === "fulfilled" && log.value && log.value.found !== false) {
      _st.log = String(log.value.tail || "").trim();
    }
    if (runs.status === "fulfilled" && Array.isArray(runs.value)) {
      for (const r of runs.value) {
        if (r.kind !== "dispatch" || !r.run_id)
          continue;
        try {
          const d = await _json(`/api/sprints/dispatch/${encodeURIComponent(r.run_id)}`);
          if ((d.outcomes || []).some((o) => Number(o.issue) === mine)) {
            _st.steps = deriveSteps(d.outcomes, mine);
            break;
          }
        } catch (_) {
        }
      }
    }
    if (_st.open && _st.issue === mine)
      _paint2();
  }
  async function _post2(url, method, payload) {
    const r = await _fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    if (!r.ok)
      throw new Error(await _errMsg(r));
    return r.json().catch(() => ({}));
  }
  function _syncForm() {
    const root2 = _root();
    const checked = root2.querySelector('input[name="fd-mode"]:checked');
    if (checked)
      _st.mode = checked.value;
    const note = root2.querySelector(".fd-note");
    if (note)
      _st.note = note.value;
  }
  function _refresh() {
    try {
      if (typeof globalThis._histForceRefresh === "function")
        globalThis._histForceRefresh();
    } catch (_) {
    }
  }
  async function submitRetry() {
    if (!_st.open || _st.pending)
      return;
    _syncForm();
    _st.pending = true;
    _st.error = "";
    _st.done = "";
    _paint2();
    try {
      const res = await _post2(
        `/api/sprints/${encodeURIComponent(_st.sprint)}/retry-child`,
        "POST",
        buildRetryBody(_st.project, _st.issue, _st.mode, _st.note)
      );
      _st.done = `Queued #${_st.issue} for retry in ${res.child_label || retryTargetLabel(_st.sprint)}.`;
      _st.editing = false;
      _st.pending = false;
      _paint2();
      _refresh();
      return true;
    } catch (e) {
      _st.error = e.message || "Retry failed";
      _st.pending = false;
      _paint2();
      return false;
    }
  }
  async function submitMoveToBacklog() {
    if (!_st.open || _st.pending)
      return;
    _st.pending = true;
    _st.error = "";
    _paint2();
    try {
      await _post2(
        `/api/issues/${_st.issue}/sprint-label`,
        "POST",
        { sprint_label: "backlog", project: _st.project }
      );
      _refresh();
      closeFailureDrawer();
    } catch (e) {
      _st.error = e.message || "Move to backlog failed";
      _st.pending = false;
      _paint2();
    }
  }
  async function _startEdit() {
    if (!_st.open || _st.pending)
      return;
    _syncForm();
    _st.pending = true;
    _st.error = "";
    _paint2();
    try {
      const j = await _json(`/api/issues/${_st.issue}/body?project=${encodeURIComponent(_st.project)}`);
      _st.spec = j.body || "";
      _st.editing = true;
    } catch (e) {
      _st.error = e.message || "Could not load spec";
    }
    _st.pending = false;
    _paint2();
  }
  async function _saveAndRetry() {
    if (!_st.open || _st.pending)
      return;
    _syncForm();
    const spec = _root().querySelector(".fd-spec-text");
    if (spec)
      _st.spec = spec.value;
    _st.pending = true;
    _st.error = "";
    _paint2();
    try {
      await _post2(`/api/issues/${_st.issue}/body`, "PUT", { body: _st.spec, project: _st.project });
    } catch (e) {
      _st.error = e.message || "Could not save spec";
      _st.pending = false;
      _paint2();
      return;
    }
    _st.pending = false;
    await submitRetry();
  }
  function isFailedStatus(status) {
    return status === void 0 || status === null || status === "" || status === "failed";
  }
  function failureDrawerInit(doc = globalThis.document, f = globalThis.fetch) {
    if (!doc || doc.__failureDrawerInit)
      return;
    doc.__failureDrawerInit = true;
    _doc = doc;
    _fetch = f ? f.bind(globalThis) : null;
    doc.addEventListener("click", (e) => {
      const t = e.target;
      if (!t || !t.closest)
        return;
      if (t.closest(".fd-close"))
        return closeFailureDrawer();
      if (t.closest(".fd-retry"))
        return void submitRetry();
      if (t.closest(".fd-backlog"))
        return void submitMoveToBacklog();
      if (t.closest(".fd-edit"))
        return void _startEdit();
      if (t.closest(".fd-spec-save"))
        return void _saveAndRetry();
      if (t.closest(".fd-spec-cancel")) {
        _st.editing = false;
        return _paint2();
      }
      const lg = t.closest("[data-fd-log]");
      if (lg) {
        if (e.preventDefault)
          e.preventDefault();
        if (!isFailedStatus(lg.dataset.fdStatus))
          return;
        if (_st.open && String(_st.issue) === String(lg.dataset.fdLog)) {
          return void openFailureDrawer({
            issue: _st.issue,
            sprint: _st.sprint,
            project: _st.project,
            title: _st.title,
            reason: _st.reason,
            showLog: true
          });
        }
        return void openFailureDrawer({
          issue: lg.dataset.fdLog,
          sprint: lg.dataset.fdSprint,
          project: lg.dataset.fdProject,
          title: lg.dataset.fdTitle,
          reason: lg.dataset.fdReason,
          showLog: true
        });
      }
      const row = t.closest("[data-fd-issue]");
      if (row && !t.closest("a")) {
        openFailureDrawer({
          issue: row.dataset.fdIssue,
          sprint: row.dataset.fdSprint,
          project: row.dataset.fdProject,
          title: row.dataset.fdTitle,
          reason: row.dataset.fdReason
        });
      }
    });
    doc.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && _st.open)
        closeFailureDrawer();
      const row = e.target && e.target.closest && e.target.closest("[data-fd-issue]");
      if (row && (e.key === "Enter" || e.key === " ")) {
        e.preventDefault();
        row.click();
      }
    });
    doc.addEventListener("change", () => {
      if (_st.open)
        _syncForm();
    });
  }

  // apps/dashboard/static/src/run/run-tickets.js
  var _esc4 = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  var STEPS2 = ["coder", "tester"];
  function fmtDuration(sec) {
    const n = Number(sec);
    if (sec === null || sec === void 0 || !Number.isFinite(n) || n < 0)
      return "";
    const s = Math.round(n);
    if (s < 60)
      return `${s}s`;
    if (s < 3600)
      return `${Math.floor(s / 60)}m ${s % 60}s`;
    return `${Math.floor(s / 3600)}h ${Math.floor(s % 3600 / 60)}m`;
  }
  function childSprintLabel(sprintLabel) {
    const m = /^(sprint-\d+)(?:\.(\d+))?$/.exec(sprintLabel || "");
    if (!m)
      return "";
    return `${m[1]}.${m[2] ? Number(m[2]) + 1 : 1}`;
  }
  function _failureReason(run, issue) {
    const o = (run.outcomes || []).filter((x) => x.issue === issue && !x.ok).pop();
    const text = String(o && o.detail || (run.sprint_failure ? "" : run.error) || "").trim();
    return text || "Step failed";
  }
  function failureSummary(step, reason) {
    const { chips, items } = parseFailure(reason, "");
    const cat = chips[0] === "tests_failed" || !chips.length && items.length ? "test failure" : chips[0] ? chips[0].replace(/[_-]+/g, " ") : "failure";
    const test = items[0] ? items[0].split("::").pop() : "";
    return [step, cat, test].filter(Boolean).join(" \xB7 ");
  }
  function deriveRows(run) {
    if (!run)
      return [];
    const statuses = run.ticket_statuses || [];
    const titles = run.ticket_titles || {};
    let currentTaken = false;
    return statuses.map((t) => {
      const outs = (run.outcomes || []).filter((o) => o.issue === t.issue);
      const steps = STEPS2.map((name) => {
        const done = outs.filter((o) => o.step === name).pop();
        if (done)
          return { name, state: done.ok ? "ok" : "failed", duration: done.duration_s };
        return { name, state: "pending" };
      });
      const row = {
        issue: t.issue,
        title: titles[String(t.issue)] || "",
        size: (run.ticket_sizes || {})[String(t.issue)] || "",
        status: t.status,
        steps,
        failed: t.status === "failed",
        current: false,
        currentStep: null,
        startedAt: null,
        reason: "",
        failedStep: null,
        summary: "",
        retryQueued: ""
      };
      const failedOuts = outs.filter((o) => !o.ok);
      if (t.status === "queued" && failedOuts.length) {
        row.retryQueued = `retry queued (${failedOuts.length}.1)`;
      }
      if (t.status === "running" && !currentTaken) {
        currentTaken = true;
        row.current = true;
        row.currentStep = run.current_step || null;
        row.startedAt = run.step_started_at || null;
        const s = steps.find((x) => x.name === row.currentStep);
        if (s)
          s.state = "running";
      }
      if (row.failed) {
        row.reason = _failureReason(run, t.issue);
        row.failedStep = (run.sprint_failure ? null : run.failed_step) || (steps.find((x) => x.state === "failed") || {}).name || "coder";
        const s = steps.find((x) => x.name === row.failedStep);
        if (s)
          s.state = "failed";
        row.summary = failureSummary(row.failedStep, row.reason);
      }
      return row;
    });
  }
  var SIZE_EST_S = { XS: 180, S: 300, M: 900, L: 1800, XL: 2700 };
  function timingBarHtml(r) {
    const actual = (r.steps || []).reduce((a, s) => a + (Number(s.duration) > 0 ? Number(s.duration) : 0), 0);
    const est = SIZE_EST_S[String(r.size || "").toUpperCase()] || 0;
    if (!est && !actual)
      return "";
    const max = Math.max(est, actual);
    const estPct = est ? est / max * 100 : 0;
    const actPct = actual / max * 100;
    const over = est && actual > est;
    return `<span class="run-tk-bar" data-ref="run.ticket-timing" data-est="${est}" data-actual="${Math.round(actual)}" style="position:relative;display:inline-block;width:96px;height:6px;flex:none">` + (est ? `<span class="run-tk-bar-est" style="position:absolute;left:0;top:0;height:100%;width:${estPct.toFixed(1)}%;background:var(--surface-2);border:1px solid var(--border);box-sizing:border-box;border-radius:3px"></span>` : "") + (actual ? `<span class="run-tk-bar-act" style="position:absolute;left:0;top:1px;height:4px;width:${actPct.toFixed(1)}%;background:${r.failed || over ? "var(--red)" : "var(--blue)"};border-radius:2px"></span>` : "") + `</span>`;
  }
  function deriveWrapUp(run) {
    if (!run || !(run.ticket_statuses || []).length)
      return null;
    const outs = (run.outcomes || []).filter((o) => o.step === "reviewer" || o.step === "documentor");
    const ticketsDone = run.ticket_statuses.every((t) => t.status === "done" || t.status === "skipped");
    let status = "queued";
    if (run.sprint_failure)
      status = "failed";
    else if (run.status === "done")
      status = "done";
    else if (ticketsDone && run.status === "running")
      status = "running";
    const dur = outs.reduce((a, o) => a + (Number(o.duration_s) > 0 ? Number(o.duration_s) : 0), 0);
    return { status, duration: dur || null, message: run.sprint_failure ? String(run.sprint_failure.message || "") : "" };
  }
  function wrapUpRowHtml(w, repairs = "") {
    if (!w)
      return "";
    const icon = w.status === "done" ? "\u2713" : w.status === "failed" ? "\u2715" : w.status === "running" ? "\u25CF" : "\u25CB";
    const color = w.status === "done" ? "var(--green)" : w.status === "failed" ? "var(--red)" : w.status === "running" ? "var(--blue)" : "var(--text-sub)";
    const d = fmtDuration(w.duration);
    return `<div class="run-tk-wrapup" data-ref="run.wrapup-row" data-status="${_esc4(w.status)}" style="display:flex;align-items:center;gap:10px;padding:8px 16px;border-top:1px solid var(--border)"><span style="color:${color};font-weight:700">${icon}</span><div style="flex:1;min-width:0"><span class="run-tk-title">Sprint wrap-up</span> <span style="color:var(--text-sub);font-size:12px">docs \xB7 review \xB7 full suite</span>` + (w.message ? `<div style="font-size:12px;color:var(--red)">${_esc4(w.message)}</div>` : "") + repairs + `</div><span class="run-tk-status">${_esc4(w.status)}${d ? ` \xB7 ${_esc4(d)}` : ""}</span></div>`;
  }
  var CHIP = {
    ok: "background:var(--green-bg);color:var(--green)",
    failed: "background:var(--red-bg);color:var(--red)",
    running: "background:var(--blue-bg);color:var(--blue)",
    pending: "background:var(--surface-2);color:var(--text-sub)"
  };
  var MARK = { ok: "\u2713", failed: "\u2715", running: "\u25CF", pending: "\u25CB" };
  function _chip(step, startedAt, nowMs) {
    let extra = "";
    if (step.state === "running") {
      const t = startedAt ? (nowMs - Date.parse(startedAt)) / 1e3 : NaN;
      extra = ` <span class="run-tk-timer" data-started="${_esc4(startedAt || "")}">${_esc4(fmtDuration(Math.max(0, t)))}</span>`;
    } else if (step.state === "ok") {
      const d = fmtDuration(step.duration);
      if (d)
        extra = ` ${_esc4(d)}`;
    }
    return `<span class="st run-tk-step" data-step="${step.name}" data-state="${step.state}" style="${CHIP[step.state]}">${step.name} ${MARK[step.state]}${extra}</span>`;
  }
  function rowHtml2(r, opts = {}) {
    const { logAttrs = "", retry = {}, nowMs = Date.now(), compact = false, repairs = "" } = opts;
    const icon = r.failed ? "\u2715" : r.status === "done" ? "\u2713" : r.status === "skipped" ? "\u2013" : r.current ? "\u25CF" : "\u25CB";
    const iconColor = r.failed ? "var(--red)" : r.status === "done" ? "var(--green)" : r.current ? "var(--blue)" : "var(--text-sub)";
    const attrs = (r.failed ? ' data-ref="run.failure-row"' : r.current ? ' data-ref="run.current-row"' : "") + ` data-issue="${_esc4(r.issue)}" data-status="${_esc4(r.status)}"`;
    const style = r.failed ? "background:var(--red-bg)" : r.current ? "background:var(--blue-bg);box-shadow:inset 3px 0 0 var(--blue)" : "";
    const chips = r.retryQueued ? "" : r.steps.map((s) => _chip(s, r.startedAt, nowMs)).join("");
    const sizeChip = r.size ? `<span class="chip run-tk-size" data-ref="run.ticket-size">${_esc4(r.size)}</span>` : "";
    const title = `<span class="run-tk-title" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis${r.current ? ";font-weight:600" : ""}">${_esc4(r.title || `Ticket #${r.issue}`)}</span>${sizeChip}`;
    let body;
    if (compact) {
      body = `<div style="flex:1;min-width:0">${title}${repairs}</div><span class="run-tk-status" data-ref="run.ticket-status">${_esc4(r.retryQueued || r.status)}</span>${chips}${timingBarHtml(r)}`;
    } else if (r.failed) {
      body = `<div style="flex:1;min-width:0">${title}<div class="run-tk-reason" title="${_esc4(r.summary)}" style="font-size:12px;color:var(--red);margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${_esc4(r.summary)}</div>` + (retry.error ? `<div class="run-tk-error" role="alert" style="font-size:12px;color:var(--red);margin-top:2px">${_esc4(retry.error)}</div>` : "") + `${repairs}</div>${chips}${timingBarHtml(r)}<a class="btn sm run-tk-log" href="#" ${logAttrs}>Log</a><button class="btn sm pri run-tk-retry" type="button" data-action="retry" data-issue="${_esc4(r.issue)}"${retry.pending ? " disabled" : ""}>${retry.pending ? "Retrying\u2026" : "Retry"}</button>`;
    } else {
      const rq = r.retryQueued ? `<span class="run-tk-status run-tk-retry-queued" data-ref="run.ticket-status">${_esc4(r.retryQueued)}</span>` : "";
      body = `<div style="flex:1;min-width:0">${title}${repairs}</div>${rq}${chips}${timingBarHtml(r)}`;
    }
    const cls = "row run-tk-row" + (compact ? " run-tk-compact" : "") + (r.current ? " run-tk-current" : "") + (r.failed ? " run-tk-failed" : "");
    return `<div class="${cls}"${attrs} style="display:flex;align-items:center;gap:10px;padding:${compact ? "5px 16px" : "8px 16px"};${style}"><span style="color:${iconColor};font-weight:700">${icon}</span><span class="mono" style="color:var(--text-sub)">#${_esc4(r.issue)}</span>${body}</div>`;
  }
  var FILTERS = ["all", "failed", "queued"];
  var COLLAPSE_MIN = 2;
  var QUEUED_EXPAND_MAX = 20;
  function groupRows(rows) {
    return {
      failed: rows.filter((r) => r.failed),
      done: rows.filter((r) => r.status === "done"),
      queued: rows.filter((r) => r.status === "queued")
    };
  }
  function _range(rows) {
    const ns = rows.map((r) => r.issue);
    return ns.length > 1 ? `#${Math.min(...ns)} to #${Math.max(...ns)}` : `#${ns[0]}`;
  }
  function runTicketsHtml(run, opts = {}) {
    const rows = deriveRows(run);
    const child = childSprintLabel(run && run.sprint_label);
    const retryState = opts.retry || {};
    const filter = FILTERS.includes(opts.filter) ? opts.filter : "all";
    const expanded = opts.expanded || {};
    const g = groupRows(rows);
    const ap = { project: run && run.repo ? String(run.repo).split("/").pop() : "", sprint: run && run.sprint_label };
    const matches = (a) => !a.project || String(a.project).split("/").pop() === ap.project;
    const acts = (opts.repairs || []).filter(matches);
    const one = (r) => rowHtml2(r, {
      repairs: repairsHtml(repairsFor(acts, { project: void 0, sprint: ap.sprint, ticket: r.issue })),
      retry: retryState[r.issue] || {},
      nowMs: opts.nowMs,
      logAttrs: opts.logAttrs ? opts.logAttrs(r) : ""
    });
    let list = "";
    if (!rows.length) {
      list = `<div class="row" style="padding:12px 16px;color:var(--text-sub)">No tickets</div>`;
    } else if (filter === "failed") {
      list = g.failed.map(one).join("") || `<div class="row" style="padding:12px 16px;color:var(--text-sub)">No failed tickets</div>`;
    } else if (filter === "queued") {
      list = g.queued.map(one).join("") || `<div class="row" style="padding:12px 16px;color:var(--text-sub)">No queued tickets</div>`;
    } else {
      const groupRow = (key, label, grp) => `<div class="row run-tk-group" data-group="${key}" style="display:flex;gap:10px;padding:8px 16px;color:var(--text-muted)"><span class="mono">${_range(grp)}</span><span>${label}</span><button class="btn sm run-tk-expand" type="button" data-group="${key}" style="margin-left:auto">Expand</button></div>`;
      list = rows.map((r) => {
        if (r.status === "done" && g.done.length >= COLLAPSE_MIN && !expanded.done) {
          return r === g.done[0] ? groupRow("done", `${g.done.length} done`, g.done) : "";
        }
        if (r.status === "queued" && g.queued.length > QUEUED_EXPAND_MAX && !expanded.queued) {
          const idx = g.queued.indexOf(r);
          if (idx < QUEUED_EXPAND_MAX)
            return one(r);
          if (idx > QUEUED_EXPAND_MAX)
            return "";
          const rest = g.queued.slice(QUEUED_EXPAND_MAX);
          return groupRow("queued", `${rest.length} more queued`, rest);
        }
        return one(r);
      }).join("");
    }
    const pill = (key, label, n) => `<button class="btn sm run-tk-filter${filter === key ? " pri" : ""}" type="button" data-filter="${key}" aria-pressed="${filter === key}">${label}${n === null ? "" : ` <span class="run-tk-count">${n}</span>`}</button>`;
    const note = child ? `Retry collects failed tickets into <b style="color:var(--text)">${_esc4(child)}</b>. It runs after this sprint finishes, or right away if nothing else is running.` : "Retry collects failed tickets into a child sprint.";
    return `<section class="card" data-ref="run.tickets" style="margin-bottom:12px;background:var(--surface);border:1px solid var(--border);border-radius:10px"><div style="display:flex;align-items:center;gap:8px;padding:12px 16px"><b>Tickets</b><span style="margin-left:auto;display:flex;gap:6px" data-ref="run.filters">${pill("all", "All", null)}${pill("failed", "Failed", g.failed.length)}${pill("queued", "Queued", g.queued.length)}</span></div>${list}${filter === "all" ? wrapUpRowHtml(deriveWrapUp(run), repairsHtml(repairsFor(acts, { project: void 0, sprint: ap.sprint, ticket: null }))) : ""}<div data-ref="run.child-retry-note" style="padding:10px 16px;border-top:1px solid var(--border);background:var(--surface-2);border-radius:0 0 10px 10px;color:var(--text-muted);font-size:12px">${note}</div></section>`;
  }
  var _s2 = { run: null, retry: {}, timer: null, filter: "all", expanded: {}, pending: false };
  function _mount() {
    return typeof document !== "undefined" ? document.getElementById("run-tickets-mount") : null;
  }
  function _paint3() {
    const m = _mount();
    const ph = m && runPlaceholderHtml(_s2.pending ? "loading" : runLoadState(), "tickets");
    if (m && ph !== null) {
      m.innerHTML = ph;
      _syncTimer();
      return;
    }
    if (m)
      m.innerHTML = runTicketsHtml(_s2.run, {
        retry: _s2.retry,
        filter: _s2.filter,
        expanded: _s2.expanded,
        repairs: getActions(),
        logAttrs: (r) => {
          const run = _s2.run || {};
          return `data-fd-log="${_esc4(r.issue)}" data-fd-sprint="${_esc4(run.sprint_label || "")}" data-fd-status="${_esc4(r.status)}" data-fd-project="${_esc4(run.repo || "")}" data-fd-title="${_esc4(r.title || "")}" data-fd-reason="${_esc4(r.reason || "")}"`;
        }
      });
    _syncTimer();
  }
  function _tick() {
    const m = _mount();
    if (!m)
      return;
    m.querySelectorAll(".run-tk-timer").forEach((el) => {
      const t0 = Date.parse(el.dataset.started);
      if (Number.isFinite(t0))
        el.textContent = fmtDuration(Math.max(0, (Date.now() - t0) / 1e3));
    });
  }
  function _syncTimer() {
    const m = _mount();
    const live = !!(m && m.querySelector(".run-tk-timer"));
    if (live && !_s2.timer)
      _s2.timer = setInterval(_tick, 1e3);
    else if (!live && _s2.timer) {
      clearInterval(_s2.timer);
      _s2.timer = null;
    }
  }
  async function runTicketsUpdate(live, f = globalThis.fetch) {
    const runId = live && live.dispatch && live.dispatch.run_id;
    if (runLoadState() !== "ready") {
      _paint3();
      return;
    }
    if (!runId) {
      _s2.run = null;
      _paint3();
      return;
    }
    _s2.pending = !_s2.run;
    if (_s2.pending)
      _paint3();
    try {
      const cs = globalThis.commanderStatus;
      if (cs && cs.dispatchRunCached)
        _s2.run = await cs.dispatchRunCached(runId) || _s2.run;
      else {
        const r = await f(`/api/sprints/dispatch/${encodeURIComponent(runId)}`);
        if (r.ok)
          _s2.run = await r.json();
      }
    } catch (_) {
    }
    _s2.pending = false;
    _paint3();
  }
  var _planRuns = /* @__PURE__ */ new Map();
  function planRunTicketsHtml(run) {
    const rows = deriveRows(run);
    const list = rows.length ? rows.map((r) => rowHtml2(r, { compact: true })).join("") : `<div class="row run-tk-empty" data-ref="plan.running-tickets.empty" style="padding:12px 16px;color:var(--text-sub)">No tickets</div>`;
    return `<div class="run-tk-compact-list" data-ref="run.tickets" data-variant="compact">${list}</div>`;
  }
  var _planExpanded = /* @__PURE__ */ new Set();
  var planIsExpanded = (label) => _planExpanded.has(label);
  function planToggleExpanded(label, root2 = globalThis.document) {
    if (_planExpanded.has(label))
      _planExpanded.delete(label);
    else
      _planExpanded.add(label);
    const open = _planExpanded.has(label);
    const q = (sel) => root2 && root2.querySelector ? [...root2.querySelectorAll(sel)] : [];
    const esc6 = (v) => String(v).replace(/"/g, '\\"');
    q(`[data-expand-toggle="${esc6(label)}"]`).forEach((b) => b.setAttribute("aria-expanded", String(open)));
    q(`[data-ref="plan.running-tickets"][data-label="${esc6(label)}"]`).forEach((m) => {
      m.hidden = !open;
    });
    if (open)
      planRunTicketsFill(root2);
    return open;
  }
  var _planSub = false;
  function planRunTicketsSubscribe() {
    const cs = globalThis.commanderStatus;
    if (_planSub || !cs || !cs.subscribe)
      return;
    _planSub = true;
    cs.subscribe(() => {
      planRunTicketsFill();
    });
  }
  async function planRunTicketsFill(root2 = globalThis.document, f = globalThis.fetch) {
    if (!root2 || !root2.querySelectorAll)
      return;
    const mounts = [...root2.querySelectorAll('[data-ref="plan.running-tickets"]')].filter((m) => !m.hidden);
    await Promise.all(mounts.map(async (m) => {
      const id = m.dataset.runId;
      if (!id) {
        m.innerHTML = planRunTicketsHtml(null);
        return;
      }
      if (_planRuns.has(id))
        m.innerHTML = planRunTicketsHtml(_planRuns.get(id));
      try {
        const cs = globalThis.commanderStatus;
        let run;
        if (cs && cs.dispatchRunCached)
          run = await cs.dispatchRunCached(id);
        else {
          const r = await f(`/api/sprints/dispatch/${encodeURIComponent(id)}`);
          if (!r.ok)
            return;
          run = await r.json();
        }
        if (!run)
          return;
        _planRuns.set(id, run);
        if (m.isConnected !== false)
          m.innerHTML = planRunTicketsHtml(run);
      } catch (_) {
      }
    }));
  }
  async function retryTicket(issue, f = globalThis.fetch) {
    const run = _s2.run;
    if (!run || _s2.retry[issue] && _s2.retry[issue].pending)
      return;
    _s2.retry[issue] = { pending: true };
    _paint3();
    try {
      const r = await f(`/api/sprints/${encodeURIComponent(run.sprint_label)}/retry-child`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project: run.repo, tickets: [Number(issue)] })
      });
      if (!r.ok) {
        let msg = `HTTP ${r.status}`;
        try {
          const j = await r.json();
          if (j && j.detail)
            msg = typeof j.detail === "string" ? j.detail : j.detail.error || msg;
        } catch (_) {
        }
        throw new Error(msg);
      }
      delete _s2.retry[issue];
    } catch (e) {
      _s2.retry[issue] = { pending: false, error: `Could not retry: ${e.message}` };
    }
    _paint3();
  }
  function setFilter(key) {
    _s2.filter = FILTERS.includes(key) ? key : "all";
    _paint3();
  }
  function toggleGroup(key) {
    _s2.expanded[key] = !_s2.expanded[key];
    _paint3();
  }
  function runTicketsInit(doc = globalThis.document) {
    if (!doc || doc.__runTicketsInit)
      return;
    doc.__runTicketsInit = true;
    onRepairsChange(() => _paint3());
    const cs = globalThis.commanderStatus;
    if (cs && cs.onError)
      cs.onError(() => _paint3());
    doc.addEventListener("click", (e) => {
      const fl = e.target.closest && e.target.closest('[data-ref="run.tickets"] .run-tk-filter');
      if (fl)
        return setFilter(fl.dataset.filter);
      const ex = e.target.closest && e.target.closest('[data-ref="run.tickets"] .run-tk-expand');
      if (ex)
        return toggleGroup(ex.dataset.group);
      const b = e.target.closest && e.target.closest('[data-ref="run.tickets"] .run-tk-retry');
      if (b && !b.disabled)
        retryTicket(b.dataset.issue);
    });
    _paint3();
  }

  // apps/dashboard/static/src/shared/sprint-progress.js
  function snapshotProgress(snap, fallback) {
    const p = snap && snap.progress;
    if (p && Number.isFinite(p.total))
      return { done: p.done || 0, total: p.total };
    const f = fallback || {};
    return { done: f.done || 0, total: f.total || 0 };
  }
  function progressText(snap, fallback) {
    const { done, total } = snapshotProgress(snap, fallback);
    return `${done}/${total}`;
  }

  // apps/dashboard/static/src/sprint-board/plan-readiness.js
  var _store = /* @__PURE__ */ new Map();
  function planSetReadiness(label, rd) {
    if (rd)
      _store.set(label, rd);
    else
      _store.delete(label);
  }
  function planGetReadiness(label) {
    return _store.get(label) || null;
  }
  var _fmtH = (h) => Number.isInteger(h) ? String(h) : String(Math.round(h * 10) / 10);
  function planUnestimatedCount(rd) {
    const c = (rd && rd.checks || []).find((x) => x.key === "unestimated");
    return c ? c.count || 0 : 0;
  }
  function planEstimateText(rd) {
    if (!rd)
      return "";
    const missing = planUnestimatedCount(rd);
    const total = rd.ticket_count || 0;
    if (missing > 0 && missing >= total)
      return "not estimated";
    if (missing > 0)
      return `~${_fmtH(rd.estimate_hours)}h + ${missing} not estimated`;
    return `~${_fmtH(rd.estimate_hours)}h of ${_fmtH(rd.budget_hours)}h`;
  }
  var _created = /* @__PURE__ */ new Map();
  function planSetCreatedAt(label, ts) {
    if (ts)
      _created.set(label, ts);
    else
      _created.delete(label);
  }
  function planDraftAgeText(createdAt, now = Date.now()) {
    const ms = Date.parse(createdAt || "");
    if (isNaN(ms))
      return "";
    const days = Math.floor((now - ms) / 864e5);
    return days > 7 ? `draft for ${days} days` : "";
  }
  function planDraftAgeFor(label, now) {
    return planDraftAgeText(_created.get(label), now);
  }
  function planReadinessSentence(display, rd) {
    if (!rd)
      return `${display}: checking readiness`;
    if (rd.ready)
      return `${display} ready to run`;
    const parts = [];
    for (const c of rd.checks || []) {
      if (c.ok)
        continue;
      if (c.key === "missing-ac")
        parts.push(`add AC to ${c.count} ticket${c.count === 1 ? "" : "s"}`);
      else if (c.key === "unestimated")
        parts.push(`estimate ${c.count} ticket${c.count === 1 ? "" : "s"}`);
      else if (c.key === "collisions")
        parts.push(`resolve ${c.count} branch collision${c.count === 1 ? "" : "s"}`);
      else if (c.key === "budget") {
        const over = Math.round((rd.estimate_minutes - rd.budget_minutes) / 60 * 10) / 10;
        parts.push(`trim ${_fmtH(over)}h`);
      }
    }
    return `${display} not ready: ${parts.join(", ")}`;
  }
  var _SIZE_MIN = { S: 5, M: 15, L: 30, XL: 60 };
  function planSizeLetter(size) {
    const m = /^(?:size-)?(S|M|L|XL)$/i.exec(String(size || "").trim());
    return m ? m[1].toUpperCase() : null;
  }
  function planSizeChipText(size, sizeMinutes) {
    const letter = planSizeLetter(size);
    if (!letter)
      return "";
    let mins = typeof sizeMinutes === "function" ? sizeMinutes(letter) : 0;
    if (!mins)
      mins = _SIZE_MIN[letter];
    return `${letter}, ${mins}m`;
  }

  // apps/dashboard/static/src/sprint-board/plan-rows.js
  var _esc5 = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  function planPrimaryActionFor(state) {
    if (state === "running")
      return "view-run";
    if (state === "ready")
      return "run";
    return null;
  }
  function planCanDeleteDraft(planState) {
    return ["", "draft", "planned", "planning"].includes(
      String(planState || "").toLowerCase()
    );
  }
  function planCommandFor(kind, label, repo, origin) {
    const path = kind === "overnight" ? "overnight" : "dispatch";
    const body = JSON.stringify({ all: true, repo: repo || "" });
    return `curl -X POST ${origin || ""}/api/sprints/${encodeURIComponent(label)}/${path} -H 'Content-Type: application/json' -d '${body}'`;
  }
  function planProgress(live, fallbackTotal) {
    if (!live)
      return { done: 0, total: fallbackTotal || 0 };
    const legacy = (live.done_count || 0) + (live.failed_count || 0) + (live.skipped_count || 0);
    return snapshotProgress(live, { done: legacy, total: live.total_count || fallbackTotal || 0 });
  }
  function planMenuHtml(label, display, canDelete, ticketCount = 0) {
    const l = _esc5(label);
    const hasTickets = ticketCount > 0;
    const delDisabled = canDelete ? "" : ' disabled aria-disabled="true" title="Only draft sprints can be deleted"';
    const moveDisabled = hasTickets ? "" : ' disabled aria-disabled="true" title="No tickets to move"';
    const item = (act, text, extra = "", cls = "") => `<button type="button" role="menuitem" class="plan-row-menu-item${cls}" data-menu-action="${act}" data-label="${l}"${extra}>${text}</button>`;
    return `<button type="button" class="plan-row-btn plan-row-more" aria-haspopup="menu" aria-expanded="false"
      aria-label="${_esc5(display)} actions" data-menu-trigger="${l}">\u22EF</button>
    <div class="plan-row-menu" data-ref="plan.sprint-actions-menu" role="menu" hidden>
      ${item("edit", "Edit sprint")}
      ${item("move-to-backlog", ticketCount === 1 ? "Move ticket to backlog" : "Move tickets to backlog", moveDisabled)}
      ${item("preflight", "Preflight")}
      ${item("reconcile", "Reconcile")}
      ${item("copy-dispatch", "Copy dispatch command")}
      ${item("copy-overnight", "Copy overnight command")}
      ${item("delete", "Delete sprint", delDisabled, " plan-row-menu-item--danger")}
    </div>`;
  }
  function planSprintRowHtml(label, opts) {
    const { state, display, ticketCount, live, canDelete } = opts;
    const l = _esc5(label);
    const action = planPrimaryActionFor(state);
    const pct = (n, t) => t > 0 ? Math.round(n / t * 100) : 0;
    let chip2, primary, progress = "";
    if (state === "running") {
      const { done, total } = planProgress(live, ticketCount);
      chip2 = '<span class="plan-row-chip plan-row-chip--running">Running</span>';
      progress = `<div class="plan-row-bar" aria-hidden="true"><div style="width:${pct(done, total)}%"></div></div><span class="plan-row-count mono" data-ref="plan.sprint-row.progress">${done}/${total}</span>`;
      primary = `<button type="button" class="plan-row-btn" data-action="${action}"
      onclick="event.stopPropagation();_smgmtShowSubView('running')">View run</button>`;
    } else {
      chip2 = '<span class="plan-row-chip plan-row-chip--ready">Ready</span>';
      primary = `<button type="button" class="plan-row-btn plan-row-btn--pri" data-action="${action}"
      onclick="event.stopPropagation();smgmtRunSprint('${l}')">\u25B6 Run</button>`;
    }
    const runId = state === "running" && live && live.dispatch && live.dispatch.run_id || "";
    const open = !!opts.expanded;
    const tickets = state === "running" ? `<div class="plan-row-tickets" id="plan-tickets-${l}" data-ref="plan.running-tickets" data-label="${l}" data-run-id="${_esc5(runId)}"${open ? "" : " hidden"}></div>` : "";
    return `<div class="plan-row-wrap">${_rowInner(label, display, ticketCount, state, chip2, progress, primary, canDelete, open)}${tickets}</div>`;
  }
  function _rowInner(label, display, ticketCount, state, chip2, progress, primary, canDelete, open) {
    const l = _esc5(label);
    const toggle = state === "running" ? `<button type="button" class="plan-row-btn plan-row-expand" data-expand-toggle="${l}" data-ref="plan.sprint-row.expander" aria-expanded="${open ? "true" : "false"}" aria-controls="plan-tickets-${l}" aria-label="${_esc5(display)} tickets">\u25BE</button>` : "";
    return `<div class="plan-row smgmt-sprint-unit-row" id="smgmt-card-${l}" data-label="${l}"
      data-ref="plan.sprint-row-${state}">
    ${toggle}${chip2}<b class="plan-row-name smgmt-sprint-name">${_esc5(display)}</b>
    <span class="plan-row-meta">${ticketCount} ticket${ticketCount === 1 ? "" : "s"}${state === "running" ? "" : planDraftAgeFor(label) ? ` \xB7 ${_esc5(planDraftAgeFor(label))}` : ""}</span>
    <span class="plan-row-spacer"></span>${progress}${primary}
    ${planMenuHtml(label, display, canDelete, ticketCount)}
  </div>`;
  }
  var _openMenu = null;
  function planCloseMenu(restoreFocus = true) {
    if (!_openMenu)
      return;
    const { menu, trigger } = _openMenu;
    menu.hidden = true;
    trigger.setAttribute("aria-expanded", "false");
    _openMenu = null;
    if (restoreFocus)
      trigger.focus();
  }
  function planOpenMenu(trigger) {
    const menu = trigger.parentElement.querySelector('[data-ref="plan.sprint-actions-menu"]');
    if (!menu)
      return;
    planCloseMenu(false);
    menu.hidden = false;
    trigger.setAttribute("aria-expanded", "true");
    _openMenu = { menu, trigger };
    const first = menu.querySelector("button:not([disabled])");
    if (first)
      first.focus();
  }
  async function _copy(text) {
    const fn = globalThis._copyTextWithFallback;
    if (typeof fn === "function")
      return fn(text);
    return navigator.clipboard.writeText(text);
  }
  async function _runMenuAction(act, label) {
    const g = globalThis;
    if (act === "preflight")
      return g.smgmtOpenPreflightWarnings(label);
    if (act === "reconcile")
      return g.smgmtReconcileSprint(label);
    if (act === "delete")
      return g.smgmtDeleteSprint(label);
    if (act === "edit")
      return g.smgmtStartRename(label, { stopPropagation() {
      } });
    if (act === "move-to-backlog")
      return g.smgmtMoveSprintTicketsToBacklog(label);
    const repo = typeof g._smgmtRepo === "function" ? g._smgmtRepo() : "";
    const text = planCommandFor(
      act === "copy-overnight" ? "overnight" : "dispatch",
      label,
      repo,
      g.location ? g.location.origin : ""
    );
    try {
      await _copy(text);
      if (typeof g._smgmtShowToast === "function")
        g._smgmtShowToast("Command copied");
    } catch (_) {
      if (typeof g._smgmtShowToast === "function")
        g._smgmtShowToast("Copy failed");
    }
  }
  function planRowsInit(doc = globalThis.document) {
    if (!doc || doc.__planRowsInit)
      return;
    doc.__planRowsInit = true;
    doc.addEventListener("click", (e) => {
      const exp = e.target.closest && e.target.closest("[data-expand-toggle]");
      if (exp) {
        e.stopPropagation();
        planToggleExpanded(exp.dataset.expandToggle, doc);
        return;
      }
      const trig = e.target.closest && e.target.closest("[data-menu-trigger]");
      if (trig) {
        e.stopPropagation();
        if (_openMenu && _openMenu.trigger === trig)
          planCloseMenu();
        else
          planOpenMenu(trig);
        return;
      }
      const item = e.target.closest && e.target.closest("[data-menu-action]");
      if (item && !item.disabled) {
        const act = item.dataset.menuAction, label = item.dataset.label;
        planCloseMenu();
        _runMenuAction(act, label);
        return;
      }
      if (_openMenu && !_openMenu.menu.contains(e.target))
        planCloseMenu(false);
    });
    doc.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && _openMenu) {
        e.preventDefault();
        planCloseMenu();
      }
    });
  }

  // apps/dashboard/static/src/sprint-board/plan-refresh.js
  var PLAN_SCROLL_QUIET_MS = 1e4;
  var _lastScrollAt = 0;
  function planNoteScroll(now = Date.now()) {
    _lastScrollAt = now;
  }
  function planLastScrollAt() {
    return _lastScrollAt;
  }
  var _TEXT_TAGS = /* @__PURE__ */ new Set(["INPUT", "TEXTAREA", "SELECT"]);
  function planIsEditing(el) {
    if (!el)
      return false;
    if (_TEXT_TAGS.has(el.tagName))
      return true;
    return !!el.isContentEditable;
  }
  function planRefreshShouldSkip({ activeElement, lastScrollAt, now }) {
    if (planIsEditing(activeElement))
      return true;
    return now - (lastScrollAt || 0) < PLAN_SCROLL_QUIET_MS && (lastScrollAt || 0) > 0;
  }
  function planRefreshInit(doc = globalThis.document) {
    if (!doc || doc.__planRefreshInit)
      return;
    doc.__planRefreshInit = true;
    doc.addEventListener("scroll", () => planNoteScroll(), { capture: true, passive: true });
    doc.addEventListener("wheel", () => planNoteScroll(), { passive: true });
    doc.addEventListener("touchmove", () => planNoteScroll(), { passive: true });
  }
  function _syncAttrs(from, to) {
    for (const a of Array.from(from.attributes)) {
      if (!to.hasAttribute(a.name))
        from.removeAttribute(a.name);
    }
    for (const a of Array.from(to.attributes)) {
      if (from.getAttribute(a.name) !== a.value)
        from.setAttribute(a.name, a.value);
    }
  }
  function planPatchChildren(oldParent, newParent) {
    const olds = Array.from(oldParent.childNodes);
    const news = Array.from(newParent.childNodes);
    const n = Math.max(olds.length, news.length);
    for (let i = 0; i < n; i++) {
      const o = olds[i], w = news[i];
      if (!w) {
        oldParent.removeChild(o);
        continue;
      }
      if (!o) {
        oldParent.appendChild(w);
        continue;
      }
      if (o.isEqualNode(w))
        continue;
      const sameShell = o.nodeType === 1 && w.nodeType === 1 && o.tagName === w.tagName && o.id === w.id && (o.id || o.className === w.className);
      if (sameShell) {
        _syncAttrs(o, w);
        planPatchChildren(o, w);
      } else {
        oldParent.replaceChild(w, o);
      }
    }
  }
  function planPatchHtml(el, html) {
    const tpl = el.ownerDocument.createElement("div");
    tpl.innerHTML = html;
    planPatchChildren(el, tpl);
  }

  // apps/dashboard/static/src/sprint-board/plan-not-ready.js
  var PLAN_COLLAPSED_ROWS = 5;
  var _esc6 = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  var DEFAULT_MINUTES = { S: 5, M: 15, L: 30, XL: 60 };
  function _fmtMin2(m) {
    if (m >= 60) {
      const h = m / 60;
      return `${Number.isInteger(h) ? h : Math.round(h * 10) / 10}h`;
    }
    return `${m}m`;
  }
  function planReadinessItems(pf, opts = {}) {
    const srv = pf && pf.sprint_readiness;
    if (srv && Array.isArray(srv.checks)) {
      return srv.checks.map((c) => ({
        key: c.key,
        ok: c.ok,
        count: c.count,
        text: c.text,
        action: c.action || null
      }));
    }
    const w = pf && pf.warnings || {};
    const missingAc = (w.missing_ac || []).length;
    const unest = (w.unestimated || []).length;
    const collisions = pf && Array.isArray(pf.cycle) && pf.cycle.length ? pf.cycle.length : 0;
    const sizeMin = opts.sizeMinutes || ((l) => DEFAULT_MINUTES[l] || 0);
    const cap = opts.budgetMinutes > 0 ? opts.budgetMinutes : 180;
    const tickets = pf && pf.dag && pf.dag.tickets || [];
    const total = tickets.reduce((a, t) => a + (t.size ? sizeMin(t.size) : 0), 0);
    const over = total > cap;
    const plural2 = (n, s) => `${n} ${s}${n === 1 ? "" : "s"}`;
    return [
      {
        key: "missing-ac",
        ok: missingAc === 0,
        count: missingAc,
        text: missingAc ? `${plural2(missingAc, "ticket")} missing AC` : "All tickets have AC"
      },
      {
        key: "unestimated",
        ok: unest === 0,
        count: unest,
        text: unest ? `${plural2(unest, "ticket")} not estimated` : "All tickets estimated"
      },
      {
        key: "collisions",
        ok: collisions === 0,
        count: collisions,
        text: collisions ? `${plural2(collisions, "branch collision")}` : "No branch collisions"
      },
      {
        key: "budget",
        ok: !over,
        count: total,
        text: over ? `Over budget (${_fmtMin2(total - cap)} over ${_fmtMin2(cap)})` : `Fits budget (${_fmtMin2(cap - total)} headroom)`
      }
    ];
  }
  function planIsNotReady(pf, opts = {}) {
    if (!pf)
      return false;
    if (pf.ok === false)
      return true;
    if (pf.sprint_readiness)
      return !pf.sprint_readiness.ready;
    return planReadinessItems(pf, opts).some((i) => !i.ok);
  }
  function planTicketRows(pf) {
    const missing = new Set(pf && pf.warnings && pf.warnings.missing_ac || []);
    return (pf && pf.dag && pf.dag.tickets || []).map((t) => ({
      number: t.number,
      title: t.title || "",
      hasAc: !missing.has(t.id),
      size: t.size || null,
      estimateStatus: t.estimate_status || ""
    }));
  }
  function _checklistHtml(items) {
    return `<div class="plan-checklist" data-ref="plan.readiness-checklist">` + items.map(
      (i) => `<div class="plan-check plan-check--${i.ok ? "pass" : "fail"}" data-check="${i.key}" data-status="${i.ok ? "pass" : "fail"}"><span class="plan-check-icon" aria-hidden="true">${i.ok ? "\u2713" : "\u2715"}</span><span class="plan-check-text"><span class="plan-visually-hidden">${i.ok ? "Pass: " : "Fail: "}</span>${_esc6(i.text)}</span>` + (!i.ok && i.action ? `<button type="button" class="plan-row-btn plan-check-action" data-check-action="${_esc6(i.action.type)}" data-check="${_esc6(i.key)}">${_esc6(i.action.label)}</button>` : "") + `</div>`
    ).join("") + `</div>`;
  }
  function _ticketRowHtml(t, sizeMinutes) {
    const ac = t.hasAc ? '<span class="plan-chip plan-chip--ok" data-chip="ac">AC \u2713</span>' : '<span class="plan-chip plan-chip--warn" data-chip="ac">no AC</span>';
    const size = t.size ? `<span class="plan-chip plan-chip--size" data-chip="size" data-size="${_esc6(t.size)}">${_esc6(planSizeChipText(t.size, sizeMinutes) || t.size)}</span>` : `<span class="plan-chip plan-chip--none" data-chip="size" title="${_esc6(t.estimateStatus || "No estimate yet; no retry queued")}">not estimated</span>`;
    return `<div class="plan-ticket-row" data-issue="${_esc6(t.number)}"><span class="mono plan-ticket-num">#${_esc6(t.number)}</span><span class="plan-ticket-title">${_esc6(t.title)}</span>${ac}${size}</div>`;
  }
  function planNotReadyHtml(label, opts) {
    const { display, pf, busy, error, budgetMinutes, sizeMinutes, expanded } = opts;
    const l = _esc6(label);
    const items = planReadinessItems(pf, { budgetMinutes, sizeMinutes });
    const ready = !planIsNotReady(pf, { budgetMinutes, sizeMinutes });
    const rows = planTicketRows(pf);
    const hidden = expanded ? 0 : Math.max(0, rows.length - PLAN_COLLAPSED_ROWS);
    const shown = hidden ? rows.slice(0, PLAN_COLLAPSED_ROWS) : rows;
    const more = hidden ? `<button type="button" class="plan-row-btn plan-show-more" data-action="show-more" data-label="${l}">Show ${hidden} more</button>` : expanded && rows.length > PLAN_COLLAPSED_ROWS ? `<button type="button" class="plan-row-btn plan-show-more" data-action="show-less" data-label="${l}">Show fewer</button>` : "";
    const chip2 = ready ? '<span class="plan-row-chip plan-row-chip--ready">Ready</span>' : '<span class="plan-row-chip plan-row-chip--warn">Not ready</span>';
    const fix = `<button type="button" class="plan-row-btn${ready ? "" : " plan-row-btn--pri"}" data-action="fix-readiness" data-label="${l}"${busy ? ' disabled aria-disabled="true"' : ""}>${busy ? "Fixing\u2026" : "Fix readiness"}</button>`;
    const run = ready ? `<button type="button" class="plan-row-btn plan-row-btn--pri" data-action="run" data-label="${l}">\u25B6 Run</button>` : `<button type="button" class="plan-row-btn" data-action="run" disabled aria-disabled="true">\u25B6 Run</button>`;
    const waitMsg = busy && opts.waiting ? `<div class="plan-fix-waiting" role="status" data-ref-role="fix-waiting">${_esc6(opts.waiting)}</div>` : "";
    const err = error ? `<div class="plan-fix-error" role="alert" data-ref-role="fix-error">${_esc6(error)}</div>` : "";
    return `<div class="plan-not-ready${ready ? " plan-not-ready--ready" : ""}" id="smgmt-card-${l}" data-label="${l}" data-ref="plan.sprint-not-ready" data-expanded="true">
    <div class="plan-not-ready-head" style="position:relative">${chip2}<b class="plan-row-name smgmt-sprint-name">${_esc6(display)}</b>
      <span class="plan-row-meta">${rows.length} ticket${rows.length === 1 ? "" : "s"}${pf && pf.sprint_readiness ? ` \xB7 ${_esc6(planEstimateText(pf.sprint_readiness))}` : ""}${planDraftAgeFor(label) ? ` \xB7 ${_esc6(planDraftAgeFor(label))}` : ""}</span>
      <span class="plan-row-spacer"></span>${fix}${run}${planMenuHtml(label, display, true, rows.length)}</div>
    ${waitMsg}${err}${_checklistHtml(items)}
    <div class="plan-ticket-rows">${shown.map((t) => _ticketRowHtml(t, sizeMinutes)).join("")}</div>${more}
  </div>`;
  }
  async function _getPreflight(label, repo, fetchFn, fresh = false) {
    if (!fresh)
      return preflightFor(label, repo, fetchFn);
    preflightCacheClear();
    const r = await fetchFn(
      `/api/sprints/${encodeURIComponent(label)}/preflight?project=${encodeURIComponent(repo)}`
    );
    if (!r.ok)
      throw new Error(`preflight ${r.status}`);
    return r.json();
  }
  function planParseSse(text) {
    const out = [];
    for (const block of String(text || "").split(/\n\n+/)) {
      let event = "message";
      const data = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:"))
          event = line.slice(6).trim();
        else if (line.startsWith("data:"))
          data.push(line.slice(5).trim());
      }
      if (!data.length)
        continue;
      let d = data.join("\n");
      try {
        d = JSON.parse(d);
      } catch (_) {
      }
      out.push({ event, data: d });
    }
    return out;
  }
  function planFixErrorsText(frames) {
    const done = frames.filter((fr) => fr.event === "done").pop();
    const errs = done && done.data && Array.isArray(done.data.errors) ? done.data.errors : [];
    return errs.length ? `Fix readiness hit ${errs.length} error(s): ${errs.join("; ")}` : "";
  }
  function planFixWaitingText(frames) {
    const w = frames.filter((fr) => fr.event === "log" && /^Waiting for a free ICA slot/.test(String(fr.data)));
    return w.length ? String(w[w.length - 1].data) : "";
  }
  async function planFixReadiness(view) {
    const { label, repo, state } = view;
    const f = view.fetch || globalThis.fetch;
    if (state.busy)
      return;
    state.busy = true;
    state.error = null;
    view.render();
    try {
      const res = await f(
        `/api/sprints/${encodeURIComponent(label)}/preflight-fix?project=${encodeURIComponent(repo)}`,
        { method: "POST" }
      );
      if (!res.ok)
        throw new Error(`Fix readiness failed (${res.status})`);
      let frames = [];
      if (res.body && res.body.getReader && typeof TextDecoder !== "undefined") {
        const reader = res.body.getReader();
        const dec = new TextDecoder();
        let buf = "";
        for (; ; ) {
          const { value, done } = await reader.read();
          if (done)
            break;
          buf += dec.decode(value, { stream: true });
          frames = planParseSse(buf);
          const w = planFixWaitingText(frames);
          if (w !== (state.waiting || "")) {
            state.waiting = w;
            view.render();
          }
        }
      } else if (res.text) {
        frames = planParseSse(await res.text());
      }
      state.waiting = "";
      state.error = planFixErrorsText(frames) || null;
      state.pf = await _getPreflight(label, repo, f, true);
    } catch (e) {
      state.error = e && e.message ? e.message : "Fix readiness failed";
    } finally {
      state.busy = false;
      view.render();
    }
  }
  var _states = /* @__PURE__ */ new Map();
  function _capOpts() {
    const g = globalThis;
    return {
      budgetMinutes: typeof g._smgmtBudgetMinutes === "function" ? g._smgmtBudgetMinutes() : 180,
      sizeMinutes: typeof g._sizeMinutes === "function" ? g._sizeMinutes : void 0
    };
  }
  function _renderInto(label, display) {
    const st = _states.get(label);
    const unit = document.getElementById(`smgmt-unit-${label}`);
    if (!st || !unit)
      return;
    planPatchHtml(unit, planNotReadyHtml(label, { display, ...st, ..._capOpts() }));
  }
  async function planHydrateNotReady(label, display, repo, fetchFn = globalThis.fetch, onReadiness) {
    if (!label || !repo)
      return;
    try {
      const pf = await _getPreflight(label, repo, fetchFn);
      planSetReadiness(label, pf.sprint_readiness || null);
      if (typeof onReadiness === "function")
        onReadiness(label, pf.sprint_readiness || null);
      if (!planIsNotReady(pf, _capOpts())) {
        const meta = globalThis.document && document.querySelector(`#smgmt-card-${label} .plan-row-meta`);
        if (meta && pf.sprint_readiness && !meta.dataset.est) {
          meta.dataset.est = "1";
          meta.textContent += ` \xB7 ${planEstimateText(pf.sprint_readiness)}`;
        }
        return;
      }
      _states.set(label, { pf, busy: false, error: null });
      _renderInto(label, display);
    } catch (_) {
    }
  }
  function planNotReadyInit(doc = globalThis.document) {
    if (!doc || doc.__planNotReadyInit)
      return;
    doc.__planNotReadyInit = true;
    doc.addEventListener("click", (e) => {
      const btn = e.target.closest && e.target.closest('[data-action="fix-readiness"]');
      if (!btn || btn.disabled)
        return;
      const label = btn.dataset.label;
      const st = _states.get(label);
      if (!st)
        return;
      const g = globalThis;
      const repo = typeof g._smgmtRepo === "function" ? g._smgmtRepo() : "";
      const display = typeof g.sprintLabelDisplay === "function" ? g.sprintLabelDisplay(label) : label;
      planFixReadiness({ label, repo, state: st, render: () => _renderInto(label, display) });
    });
    doc.addEventListener("click", (e) => {
      const btn = e.target.closest && e.target.closest('[data-action="show-more"],[data-action="show-less"]');
      if (!btn)
        return;
      const label = btn.dataset.label;
      const st = _states.get(label);
      if (!st)
        return;
      st.expanded = btn.dataset.action === "show-more";
      const g = globalThis;
      _renderInto(label, typeof g.sprintLabelDisplay === "function" ? g.sprintLabelDisplay(label) : label);
    });
    doc.addEventListener("click", (e) => {
      const btn = e.target.closest && e.target.closest("[data-check-action]");
      if (!btn)
        return;
      const unit = btn.closest("[data-label]");
      const label = unit && unit.dataset.label;
      const g = globalThis;
      const type = btn.dataset.checkAction;
      if (type === "draft_ac" || type === "estimate") {
        const st = _states.get(label);
        const repo = typeof g._smgmtRepo === "function" ? g._smgmtRepo() : "";
        const display = typeof g.sprintLabelDisplay === "function" ? g.sprintLabelDisplay(label) : label;
        if (st)
          planFixReadiness({ label, repo, state: st, render: () => _renderInto(label, display) });
      } else if (typeof g.smgmtOpenPreflightWarnings === "function") {
        g.smgmtOpenPreflightWarnings(label);
      }
    });
    doc.addEventListener("click", (e) => {
      const btn = e.target.closest && e.target.closest('.plan-not-ready [data-action="run"]');
      if (!btn || btn.disabled)
        return;
      if (typeof globalThis.smgmtRunSprint === "function")
        globalThis.smgmtRunSprint(btn.dataset.label);
    });
  }

  // apps/dashboard/static/src/sprint-board/plan-backlog.js
  var _esc7 = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  var PLAN_BACKLOG_FILTERS = ["all", "ready", "needs-ac", "unestimated"];
  var PLAN_BACKLOG_SIZES = ["S", "M", "L", "XL"];
  var FILTER_TEXT = { all: "All", ready: "Ready", "needs-ac": "No AC", unestimated: "No estimate" };
  var _labelNames = (t) => (t.labels || []).map((l) => typeof l === "string" ? l : l && l.name || "");
  function planTicketHasAc(t) {
    const body = (t && t.body || "").trim();
    return /^#{1,6}\s+(acceptance\s+criteria|acceptance)\b/im.test(body);
  }
  function planTicketSize(t) {
    for (const n of _labelNames(t)) {
      const m = /^size-(S|M|L|XL)$/i.exec(n);
      if (m)
        return m[1].toUpperCase();
    }
    return null;
  }
  function planSearchTickets(tickets, search) {
    const q = String(search || "").trim().toLowerCase().replace(/^#/, "");
    return (tickets || []).filter((t) => !q || String(t.title || "").toLowerCase().includes(q) || String(t.number).includes(q));
  }
  function planBacklogCounts(tickets, search) {
    const base = planSearchTickets(tickets, search);
    return {
      all: base.length,
      ready: base.filter(planTicketHasAc).length,
      "needs-ac": base.filter((t) => !planTicketHasAc(t)).length,
      unestimated: base.filter((t) => !planTicketSize(t)).length
    };
  }
  function planFilterTickets(tickets, search, filter, size = "") {
    return planSearchTickets(tickets, search).filter((t) => {
      if (size && planTicketSize(t) !== size)
        return false;
      if (filter === "unestimated")
        return !planTicketSize(t);
      if (filter === "ready")
        return planTicketHasAc(t);
      if (filter === "needs-ac")
        return !planTicketHasAc(t);
      return true;
    });
  }
  function planBacklogRowHtml(t, repo = "") {
    const size = planTicketSize(t);
    const ac = planTicketHasAc(t) ? '<span class="plan-chip plan-chip--ok" data-chip="ac" data-ac="present">AC \u2713</span>' : '<span class="plan-chip plan-chip--warn" data-chip="ac" data-ac="missing">no AC</span>';
    const sz = size ? `<span class="plan-chip plan-chip--size" data-chip="size" data-size="${size}">${size}</span>` : '<span class="plan-chip plan-chip--none" data-chip="size" data-size="">not estimated</span>';
    const url = `https://github.com/${repo}/issues/${t.number}`;
    return `<div class="plan-bl-row" data-issue="${_esc7(t.number)}"><div class="plan-bl-main"><a class="plan-bl-link" href="${_esc7(url)}" target="_blank" rel="noopener"><span class="mono plan-ticket-num">#${_esc7(t.number)}</span> <span class="plan-bl-title">${_esc7(t.title)}</span></a><div class="plan-bl-chips">${ac}${sz}</div></div></div>`;
  }
  function planBacklogListHtml(tickets, search, filter, size = "", repo = "") {
    const shown = planFilterTickets(tickets, search, filter, size);
    if (!shown.length) {
      const msg = (tickets || []).length ? "No tickets match your search." : "No backlog tickets.";
      return `<div class="plan-bl-empty" data-ref-role="empty">${msg}</div>`;
    }
    return shown.map((t) => planBacklogRowHtml(t, repo)).join("");
  }
  function planBacklogFootHtml(state) {
    const n = planFilterTickets(state.tickets, state.search, state.filter, state.size).length;
    return `<div data-role="showing">Showing ${n} of ${state.tickets.length}</div><div class="plan-bl-foot-hint">To put tickets in a sprint, use Bulk create.</div>`;
  }
  function planBacklogFiltersHtml(state) {
    const counts = planBacklogCounts(state.tickets, state.search);
    const chips = PLAN_BACKLOG_FILTERS.map((f) => `<button type="button" class="plan-bl-chip${state.filter === f ? " is-active" : ""}" data-filter="${f}" aria-pressed="${state.filter === f}">${FILTER_TEXT[f]} ${counts[f]}</button>`).join("");
    const opts = ["", ...PLAN_BACKLOG_SIZES].map((z) => `<option value="${z}"${state.size === z ? " selected" : ""}>${z ? "Size: " + z : "Size"}</option>`).join("");
    return chips + `<select class="plan-bl-size" aria-label="Filter by size">${opts}</select>`;
  }
  function planBacklogPanelHtml(state) {
    return `<aside class="plan-bl-panel" data-ref="plan.backlog-panel"><div class="plan-bl-head"><b>Backlog</b><span class="plan-chip plan-chip--none" data-role="count">${state.tickets.length}</span><span class="plan-bl-sub">tickets not in a sprint</span></div><div class="plan-bl-controls"><input type="search" class="plan-bl-search" placeholder="Search number or title\u2026" aria-label="Search backlog" value="${_esc7(state.search)}"><div class="plan-bl-chips-row" role="group" aria-label="Backlog filter" data-role="filters">${planBacklogFiltersHtml(state)}</div></div><div class="plan-bl-list" data-role="list">${planBacklogListHtml(state.tickets, state.search, state.filter, state.size, state.repo)}</div><div class="plan-bl-foot" data-role="foot">${planBacklogFootHtml(state)}</div></aside>`;
  }
  var _state = { tickets: [], search: "", filter: "all", size: "", repo: "" };
  function _mount2() {
    return typeof document !== "undefined" ? document.getElementById("plan-backlog-mount") : null;
  }
  function _refreshList() {
    const m = _mount2();
    if (!m)
      return;
    const list = m.querySelector('[data-role="list"]');
    if (list)
      planPatchHtml(list, planBacklogListHtml(_state.tickets, _state.search, _state.filter, _state.size, _state.repo));
    const count = m.querySelector('[data-role="count"]');
    if (count)
      count.textContent = String(_state.tickets.length);
    const foot = m.querySelector('[data-role="foot"]');
    if (foot)
      foot.innerHTML = planBacklogFootHtml(_state);
    const filters = m.querySelector('[data-role="filters"]');
    if (filters)
      filters.innerHTML = planBacklogFiltersHtml(_state);
  }
  function planBacklogRender(tickets) {
    _state.tickets = tickets || [];
    const g = globalThis;
    _state.repo = typeof g._smgmtRepo === "function" ? g._smgmtRepo() || "" : "";
    const m = _mount2();
    if (!m)
      return;
    if (!m.querySelector('[data-ref="plan.backlog-panel"]')) {
      m.innerHTML = planBacklogPanelHtml(_state);
    } else {
      _refreshList();
    }
  }
  function planBacklogInit(doc = globalThis.document) {
    if (!doc || doc.__planBacklogInit)
      return;
    doc.__planBacklogInit = true;
    doc.addEventListener("input", (e) => {
      if (!(e.target.closest && e.target.closest(".plan-bl-search")))
        return;
      _state.search = e.target.value;
      _refreshList();
    });
    doc.addEventListener("change", (e) => {
      if (!(e.target.closest && e.target.closest(".plan-bl-size")))
        return;
      _state.size = e.target.value;
      _refreshList();
    });
    doc.addEventListener("click", (e) => {
      const b = e.target.closest && e.target.closest(".plan-bl-chip[data-filter]");
      if (!b)
        return;
      _state.filter = b.dataset.filter;
      _refreshList();
    });
  }

  // apps/dashboard/static/src/shell/skeleton.js
  function skeletonHtml(rows = 3, label = "Loading") {
    const bars = Array.from({ length: rows }, (_, i) => `<div class="skel skel-row" style="width:${92 - i * 12}%"></div>`).join("");
    return `<div class="skel-block" role="status" aria-busy="true" aria-label="${label}">${bars}</div>`;
  }

  // apps/dashboard/static/src/sprint-board/board-render.js
  var _smgmtResolvedAncestors = /* @__PURE__ */ new Set();
  var _smgmtAggregateCards = null;
  function _smgmtBuildAggCards(agg) {
    const sections = agg.sections || {};
    const all = [
      ...sections.running || [],
      ...sections.needs_rework || [],
      ...sections.ready_to_merge || [],
      ...sections.draft || [],
      ...sections.lineage || []
    ];
    const idx = {};
    for (const card of all) {
      if (card.label)
        idx[card.label] = card;
      for (const cl of card.chain || []) {
        if (!idx[cl])
          idx[cl] = card;
      }
    }
    return idx;
  }
  function _smgmtAggToRenderData(agg) {
    const sections = agg.sections || {};
    const allCards = [
      ...sections.running || [],
      ...sections.needs_rework || [],
      ...sections.ready_to_merge || [],
      ...sections.draft || [],
      ...sections.lineage || []
    ];
    const _ranStates = /* @__PURE__ */ new Set([
      "running",
      "needs_rework",
      "ready_to_merge",
      "partial_finished",
      "failed",
      "completed"
    ]);
    const issues = [];
    const sprintLabels = /* @__PURE__ */ new Set();
    const sprint_has_run = {};
    const sprint_parents = {};
    const aggregateBuckets = {};
    const sectionEntries = [
      ["running", sections.running || []],
      ["needs_rework", sections.needs_rework || []],
      ["ready_to_merge", sections.ready_to_merge || []],
      ["draft", sections.draft || []],
      ["lineage", sections.lineage || []]
    ];
    const _postRunSections = /* @__PURE__ */ new Set(["needs_rework", "ready_to_merge"]);
    const staleNoTicketLabels = /* @__PURE__ */ new Set();
    for (const [sectionName, cards] of sectionEntries) {
      for (const card of cards) {
        const label = card.label;
        if (!label)
          continue;
        sprintLabels.add(label);
        aggregateBuckets[label] = sectionName;
        sprint_has_run[label] = _ranStates.has(card.lifecycle_state);
        if (card.stale_no_tickets && _postRunSections.has(sectionName)) {
          staleNoTicketLabels.add(label);
        }
        for (const t of card.tickets || []) {
          issues.push({ ...t, sprint_label: label });
        }
        const chain = card.chain || [];
        for (let i = 0; i < chain.length; i++) {
          const cl = chain[i];
          sprintLabels.add(cl);
          if (!(cl in aggregateBuckets))
            aggregateBuckets[cl] = "lineage";
          if (!(cl in sprint_has_run))
            sprint_has_run[cl] = sprint_has_run[label];
        }
        for (let i = 1; i < chain.length; i++) {
          if (!sprint_parents[chain[i]])
            sprint_parents[chain[i]] = chain[i - 1];
        }
      }
    }
    const signoffWaiting = (sections.needs_signoff || []).map((c) => c.label).filter(Boolean);
    for (const t of (sections.backlog || {}).tickets || []) {
      issues.push({ ...t, sprint_label: null });
    }
    const order = [...sprintLabels].sort((a, b) => {
      const ma = String(a).match(/^sprint-(\d+)(?:\.(\d+))?$/);
      const mb = String(b).match(/^sprint-(\d+)(?:\.(\d+))?$/);
      if (!ma || !mb)
        return String(a).localeCompare(String(b));
      const na = parseInt(ma[1], 10);
      const nb = parseInt(mb[1], 10);
      if (na !== nb)
        return na - nb;
      return parseInt(ma[2] || 0, 10) - parseInt(mb[2] || 0, 10);
    });
    const sprintNumSet = /* @__PURE__ */ new Set();
    for (const l of order) {
      const m = String(l).match(/^sprint-(\d+)/);
      if (m)
        sprintNumSet.add(parseInt(m[1], 10));
    }
    const sprints = [...sprintNumSet].sort((a, b) => a - b);
    const finished_sprints = allCards.filter((c) => c.lifecycle_state === "completed" && c.label).map((c) => c.label);
    return {
      sprints,
      order,
      issues,
      finished_sprints,
      merged_sprints: [...finished_sprints],
      sprint_parents,
      sprint_rerun_into: {},
      sprint_plan_states: {},
      sprint_has_run,
      sprint_signoff: {},
      _aggregateBuckets: aggregateBuckets,
      _signoffWaiting: signoffWaiting,
      _staleNoTicketLabels: staleNoTicketLabels
    };
  }
  function _smgmtSignoffState(label) {
    if (typeof globalThis !== "undefined" && globalThis._commanderFeatures && globalThis._commanderFeatures.signoff !== true) {
      return null;
    }
    return (_smgmtData && _smgmtData.sprint_signoff || {})[label] || null;
  }
  function _smgmtSignoffBadgeHtml(label) {
    if (_smgmtSignoffState(label) !== "pending")
      return "";
    return '<span class="sc-signoff-badge">Pending sign-off</span>';
  }
  function _smgmtSignoffActionsHtml(label) {
    if (_smgmtSignoffState(label) !== "pending")
      return "";
    const e = escHtml(label);
    return `<button class="smgmt-approve-btn" type="button" onclick="smgmtApproveSprint('${e}')"><i class="ti ti-check"></i> Approve</button><button class="smgmt-reject-btn" type="button" onclick="smgmtRejectSprint('${e}')"><i class="ti ti-x"></i> Reject</button>`;
  }
  function _smgmtGoalRequired() {
    const f = typeof globalThis !== "undefined" && globalThis._commanderFeatures;
    if (!f)
      return false;
    return f.goal_required === true;
  }
  async function loadSprintMgmt2(silent, optimisticRunningLabel) {
    const listEl = document.getElementById("smgmt-sprint-list");
    if (!listEl)
      return;
    const repo = _cachedFullRepo[_slug] || null;
    if (!repo) {
      listEl.innerHTML = '<div class="loading-msg">Project not found.</div>';
      return;
    }
    if (!silent) {
      listEl.innerHTML = skeletonHtml(4, "Loading sprints");
      for (const k of Object.keys(_smgmtFinishCards))
        delete _smgmtFinishCards[k];
    }
    try {
      if (typeof sprintHealthStripInit === "function") {
        sprintHealthStripInit(_slug);
      }
      if (typeof _smgmtEnsureCapData === "function") {
        _smgmtEnsureCapData();
      }
      _smgmtAggregateCards = null;
      const aggResp = await fetch(
        "/api/board?project=" + encodeURIComponent(repo)
      );
      if (!aggResp.ok) {
        let msg = "Failed to load board.";
        const d = await aggResp.json().catch(() => null);
        const detail = d && typeof d.detail === "string" ? d.detail : "";
        if (aggResp.status === 429 || /rate limit/i.test(detail)) {
          msg = detail || "GitHub API rate limit reached. Retry shortly.";
        }
        throw new Error(msg);
      }
      const agg = await aggResp.json();
      _smgmtAggregateCards = _smgmtBuildAggCards(agg);
      if (typeof window !== "undefined")
        window._smgmtAggregateCards = _smgmtAggregateCards;
      if (_smgmtLiveCacheRepo !== repo) {
        _smgmtLiveCacheRepo = repo;
        for (const k of Object.keys(_smgmtLiveCache))
          delete _smgmtLiveCache[k];
      }
      if (typeof _smgmtLingerRestore === "function")
        _smgmtLingerRestore(repo);
      const prevRunningAgg = new Set(_smgmtRunningLabels);
      _smgmtRunningLabels = /* @__PURE__ */ new Set();
      _smgmtAnySprintRunning = false;
      for (const card of (agg.sections || {}).running || []) {
        if (card.label)
          _smgmtRunningLabels.add(card.label);
      }
      _smgmtAnySprintRunning = _smgmtRunningLabels.size > 0;
      for (const label of prevRunningAgg) {
        if (!_smgmtRunningLabels.has(label) && typeof _smgmtLingerStart === "function") {
          _smgmtLingerStart(label);
        }
      }
      if (optimisticRunningLabel) {
        _smgmtRunningLabels.add(optimisticRunningLabel);
        _smgmtAnySprintRunning = true;
      }
      const data = _smgmtAggToRenderData(agg);
      _smgmtRender(data);
      _smgmtLivePollRestart();
      const lingerLbl = typeof _smgmtPrimaryRunningLabel === "function" ? _smgmtPrimaryRunningLabel() : null;
      if (lingerLbl && typeof _smgmtRunningViewUpdate === "function") {
        const live = typeof _smgmtLingerLive === "function" ? _smgmtLingerLive(lingerLbl) : _smgmtLiveCache[lingerLbl] || null;
        _smgmtRunningViewUpdate(lingerLbl, live);
      } else if (typeof _smgmtRunningViewUpdate === "function") {
        _smgmtRunningViewUpdate(null, null);
      }
    } catch (err) {
      if (!silent) {
        const msg = err && err.message ? err.message : "Failed to load sprints.";
        listEl.innerHTML = `<div class="loading-msg">${escHtml(msg)}</div>`;
      }
    }
  }
  function _smgmtSprintLabelSortKey(label) {
    const m = String(label).match(/^sprint-(\d+(?:\.\d+)*)$/);
    if (!m)
      return [Infinity];
    return m[1].split(".").map((n) => parseInt(n, 10));
  }
  function _smgmtSprintBaseLabel(label) {
    const m = String(label).match(/^sprint-(\d+)(?:\.(\d+))?$/);
    return m ? `sprint-${m[1]}` : String(label);
  }
  function _smgmtSprintSubIndex(label) {
    const m = String(label).match(/^sprint-(\d+)(?:\.(\d+))?$/);
    return m && m[2] ? parseInt(m[2], 10) : 0;
  }
  function _smgmtChildrenForParent(parentLabel, parents, order) {
    const fromMeta = (order || []).filter(
      (l) => (parents || {})[l] === parentLabel
    );
    const fromLabel = _smgmtSprintSubIndex(parentLabel) === 0 ? (order || []).filter(
      (l) => l !== parentLabel && _smgmtSprintBaseLabel(l) === parentLabel && _smgmtSprintSubIndex(l) > 0
    ) : [];
    return [.../* @__PURE__ */ new Set([...fromMeta, ...fromLabel])];
  }
  function _smgmtCompareSprintLabels(a, b) {
    const ka = _smgmtSprintLabelSortKey(a);
    const kb = _smgmtSprintLabelSortKey(b);
    for (let i = 0; i < Math.max(ka.length, kb.length); i++) {
      const d = (ka[i] ?? -1) - (kb[i] ?? -1);
      if (d !== 0)
        return d;
    }
    return 0;
  }
  function _smgmtChildSprintLabel(parentLabel, parents, rerunInto, order) {
    if (rerunInto && rerunInto[parentLabel])
      return rerunInto[parentLabel];
    const children = _smgmtChildrenForParent(parentLabel, parents, order);
    if (!children.length)
      return null;
    return [...children].sort(_smgmtCompareSprintLabels)[children.length - 1];
  }
  function _smgmtLatestLineageLabel(baseLabel, parents, rerunInto, order) {
    const base = _smgmtSprintBaseLabel(baseLabel);
    const members = (order || []).filter(
      (l) => l === base || _smgmtSprintBaseLabel(l) === base && _smgmtSprintSubIndex(l) > 0
    );
    if (!members.length)
      return null;
    return [...members].sort(_smgmtCompareSprintLabels)[members.length - 1];
  }
  function _smgmtShouldCollapseParent(parentLabel, parents, rerunInto, order) {
    return Boolean(
      _smgmtChildSprintLabel(parentLabel, parents, rerunInto, order)
    );
  }
  function _smgmtShouldCollapseToLineage(label, parents, rerunInto, order) {
    if (_smgmtShouldCollapseParent(label, parents, rerunInto, order))
      return true;
    const base = _smgmtSprintBaseLabel(label);
    const latest = _smgmtLatestLineageLabel(base, parents, rerunInto, order);
    if (!latest || label === latest)
      return false;
    return _smgmtCompareSprintLabels(label, latest) < 0;
  }
  function _smgmtRender(data) {
    const listEl = document.getElementById("smgmt-sprint-list");
    if (!listEl)
      return;
    _smgmtData = data;
    _smgmtUpdateSubnav();
    const sprints = data.sprints || [];
    const order = data.order || [];
    const issues = data.issues || [];
    const bySprint = {};
    const unassigned = [];
    issues.forEach((iss) => {
      const key = iss.sprint_label || null;
      if (key != null) {
        if (!bySprint[key])
          bySprint[key] = [];
        bySprint[key].push(iss);
      } else {
        unassigned.push(iss);
      }
    });
    _smgmtBySprint = bySprint;
    _smgmtRenderBacklog(unassigned);
    planBacklogInit();
    planBacklogRender(unassigned);
    const _finishedSet = new Set(data.finished_sprints || []);
    const _mergedSet = new Set(data.merged_sprints || []);
    const orderedLabelsRaw = order.length > 0 ? order.filter((l) => /^sprint-\d+(\.\d+)*$/.test(l)) : [...sprints].sort((a, b) => a - b).map((n) => `sprint-${n}`);
    const _sprintParents = data.sprint_parents || {};
    const _rerunInto = data.sprint_rerun_into || {};
    _smgmtResolvedAncestors = /* @__PURE__ */ new Set();
    const orderedLabels = orderedLabelsRaw.filter((label) => {
      if (_smgmtShouldCollapseToLineage(
        label,
        _sprintParents,
        _rerunInto,
        orderedLabelsRaw
      )) {
        const latest = _smgmtLatestLineageLabel(
          _smgmtSprintBaseLabel(label),
          _sprintParents,
          _rerunInto,
          orderedLabelsRaw
        );
        if (latest && _finishedSet.has(latest))
          return false;
        _smgmtResolvedAncestors.add(label);
        return true;
      }
      if (_mergedSet.has(label))
        return false;
      const tickets = bySprint[label] || [];
      const ticketCount = tickets.length;
      if (ticketCount > 0)
        return true;
      if (_finishedSet.has(label))
        return false;
      if (_rerunInto[label])
        return false;
      const hasChild = Object.values(_sprintParents).some(
        (parent) => parent === label
      );
      return !hasChild;
    });
    _smgmtOrderedLabels = orderedLabels;
    globalThis._smgmtKnownSprintLabels = orderedLabelsRaw;
    _smgmtFinishedLabels = _finishedSet;
    const focusGuideEl = document.getElementById("smgmt-focus-guide");
    if (focusGuideEl) {
      _lastGuideArgs = [data, orderedLabels, bySprint];
      focusGuideEl.innerHTML = _smgmtFocusGuideHtml(
        data,
        orderedLabels,
        bySprint
      );
    }
    const _planStates = data.sprint_plan_states || {};
    for (const [l, ts] of Object.entries(data.sprint_created_at || {}))
      planSetCreatedAt(l, ts);
    const _buildCard = (label) => {
      const tickets = bySprint[label] || [];
      if (_smgmtResolvedAncestors.has(label)) {
        let childLabel = _smgmtChildSprintLabel(
          label,
          _sprintParents,
          _rerunInto,
          orderedLabelsRaw
        );
        if (!childLabel) {
          const latest = _smgmtLatestLineageLabel(
            _smgmtSprintBaseLabel(label),
            _sprintParents,
            _rerunInto,
            orderedLabelsRaw
          );
          if (latest && latest !== label)
            childLabel = latest;
        }
        const cachedOutcome = _smgmtOutcomeCache[label];
        return `<div class="smgmt-sprint-unit" id="smgmt-unit-${escHtml(label)}">` + _smgmtAncestorRowHtml(label, cachedOutcome, childLabel) + `</div>`;
      }
      const bucket = _smgmtCardBucket(label, _planStates);
      if (bucket === "running" || bucket === "draft") {
        planRowsInit();
        planNotReadyInit();
        const isRun = bucket === "running";
        const rowHtml6 = planSprintRowHtml(label, {
          state: isRun ? "running" : "ready",
          display: sprintLabelDisplay(label),
          ticketCount: tickets.length,
          live: isRun ? _smgmtLiveCache[label] || null : null,
          canDelete: planCanDeleteDraft(_planStates[label]),
          expanded: isRun && planIsExpanded(label)
        });
        if (isRun)
          planRunTicketsSubscribe();
        if (isRun && typeof setTimeout === "function") {
          setTimeout(() => planRunTicketsFill(), 0);
        }
        return `<div class="smgmt-sprint-unit" id="smgmt-unit-${escHtml(label)}">${rowHtml6}</div>`;
      }
      const outcome = _smgmtRunningLabels.has(label) ? null : _smgmtOutcomeCache[label] || null;
      const parent = _sprintParents[label] || null;
      const cardHtml = _smgmtCardHtml(
        label,
        null,
        tickets,
        outcome,
        false,
        parent,
        _smgmtFinishedLabels.has(label)
      );
      return `<div class="smgmt-sprint-unit" id="smgmt-unit-${escHtml(label)}">` + cardHtml + `</div>`;
    };
    const lineageLabels = orderedLabels.filter(
      (l) => _smgmtResolvedAncestors.has(l)
    );
    const otherLabels = orderedLabels.filter(
      (l) => !_smgmtResolvedAncestors.has(l)
    );
    const mergeLabels = [];
    const reworkLabels = [];
    const runningLabels = [];
    const draftLabels = [];
    for (const lbl of otherLabels) {
      const bucket = _smgmtCardBucket(lbl, _planStates);
      if (bucket === "ready_to_merge")
        mergeLabels.push(lbl);
      else if (bucket === "needs_rework")
        reworkLabels.push(lbl);
      else if (bucket === "running")
        runningLabels.push(lbl);
      else if ((bySprint[lbl] || []).length > 0)
        draftLabels.push(lbl);
    }
    const sectionLabel = (text, cls) => `<div class="smgmt-section-label ${cls}">${text}</div>`;
    const lineageRangeLabel = (labels) => {
      if (!labels.length)
        return "Lineage";
      const first = sprintLabelDisplay(labels[0]).replace("Sprint ", "");
      const last = sprintLabelDisplay(labels[labels.length - 1]).replace(
        "Sprint ",
        ""
      );
      return first === last ? `Lineage ${first}` : `Lineage ${first} \u2192 ${last}`;
    };
    let cards = "";
    if (lineageLabels.length > 0) {
      cards += sectionLabel(
        lineageRangeLabel(lineageLabels),
        "smgmt-section-lineage"
      );
      cards += `<div class="smgmt-board-section smgmt-board-section--lineage">`;
      cards += lineageLabels.map(_buildCard).join("");
      cards += `</div>`;
    }
    if (mergeLabels.length > 0) {
      const mergeLabel = mergeLabels.length === 1 ? "Ready to merge: 1" : `Ready to merge: ${mergeLabels.length}`;
      cards += sectionLabel(mergeLabel, "smgmt-section-merge");
      cards += `<div class="smgmt-board-section smgmt-board-section--merge">`;
      cards += mergeLabels.map(_buildCard).join("");
      cards += `</div>`;
    }
    if (reworkLabels.length > 0) {
      const reworkLabel = reworkLabels.length === 1 ? "Needs rework: 1" : `Needs rework: ${reworkLabels.length}`;
      cards += sectionLabel(reworkLabel, "smgmt-section-rework");
      cards += `<div class="smgmt-board-section smgmt-board-section--rework">`;
      cards += reworkLabels.map(_buildCard).join("");
      cards += `</div>`;
    }
    if (runningLabels.length > 0) {
      const runLabel = runningLabels.length === 1 ? "Running: 1" : `Running: ${runningLabels.length}`;
      cards += sectionLabel(runLabel, "smgmt-section-running");
      cards += `<div class="smgmt-board-section smgmt-board-section--running">`;
      cards += runningLabels.map(_buildCard).join("");
      cards += `</div>`;
    }
    {
      const allDraftTickets = draftLabels.flatMap((l) => bySprint[l] || []);
      const est = _smgmtTicketsEstBreakdown(allDraftTickets);
      const n = allDraftTickets.length;
      const meta = n ? `${n} ticket${n === 1 ? "" : "s"}${est.totalMin ? ` \xB7 ${_smgmtFmtBudgetHours(est.totalMin)}` : ""}` : "";
      const anyReady = draftLabels.some((l) => {
        const rd = planGetReadiness(l);
        return rd && rd.ready;
      });
      const tip = anyReady ? "" : ' title="No sprint is ready to run yet"';
      cards += `<div class="plan-draft-head smgmt-section-label smgmt-section-draft"><span class="plan-draft-title">DRAFT \xB7 ${draftLabels.length}</span>` + (meta ? `<span class="plan-draft-meta">${escHtml(meta)}</span>` : "") + `<span class="plan-draft-spacer"></span><span class="plan-run-overnight-wrap"${tip}><button type="button" class="plan-run-overnight" id="plan-run-overnight" data-ref="ap.run-overnight"${anyReady ? "" : " disabled"} onclick="smgmtOpenRunOvernight()"><i class="ti ti-moon"></i> Run overnight</button></span></div>`;
      if (draftLabels.length === 0) {
        cards += `<div class="smgmt-sprint-unit plan-new-sprint plan-empty-draft" data-ref="plan.new-sprint" role="button" tabindex="0"><div class="plan-empty-draft-title">No draft sprints.</div><div class="plan-empty-draft-hint">Turn backlog tickets into a sprint with Bulk create.</div></div>`;
      } else {
        cards += `<div class="smgmt-board-section smgmt-board-section--draft">`;
        cards += draftLabels.map(_buildCard).join("");
        cards += `</div>`;
      }
    }
    planPatchHtml(listEl, cards || '<div class="loading-msg">No sprints found.</div>');
    const _pfLabels = orderedLabels.filter((l) => !_smgmtRunningLabels.has(l) && !_smgmtFinishedLabels.has(l));
    if (_pfLabels.length && _smgmtRepo())
      preflightPrime(_pfLabels, _smgmtRepo()).catch(() => {
      });
    for (const l of orderedLabels) {
      if (_smgmtCardBucket(l, _planStates) === "draft" && !_smgmtResolvedAncestors.has(l) && (bySprint[l] || []).length > 0) {
        planHydrateNotReady(l, sprintLabelDisplay(l), _smgmtRepo(), void 0, () => {
          const g = document.getElementById("smgmt-focus-guide");
          if (g && _lastGuideArgs)
            g.innerHTML = _smgmtFocusGuideHtml(..._lastGuideArgs);
          const rb = document.getElementById("plan-run-overnight");
          if (rb && draftLabels.some((x) => {
            const r = planGetReadiness(x);
            return r && r.ready;
          })) {
            rb.disabled = false;
            if (rb.parentElement)
              rb.parentElement.removeAttribute("title");
          }
        });
      }
    }
    _smgmtInitCapacityGauges(orderedLabels);
    _smgmtRenderAllCapBars();
    _smgmtEnsureCapData(false);
    for (const [lbl, fc] of Object.entries(_smgmtFinishCards)) {
      if (fc)
        _smgmtRenderFinishCard(lbl, fc.card, fc.branch, _smgmtRepo());
    }
    _smgmtLoadFinishCards();
    _smgmtFetchMissingOutcomes(orderedLabels, bySprint);
    _smgmtLoadEstimates(orderedLabels, bySprint);
    _smgmtCheckEstimatorHealth();
    _smgmtLoadGoals(orderedLabels);
    _preflightLoadBanners(orderedLabels, bySprint);
    _smgmtLoadConflicts(orderedLabels, bySprint);
    _smgmtLoadDepOrder(orderedLabels, bySprint);
    if (typeof _smgmtMiniRailRestoreCached === "function") {
      _smgmtMiniRailRestoreCached(orderedLabels, bySprint);
    }
    _smgmtLoadMiniRail(orderedLabels, bySprint);
    if (typeof _smgmtLoadPlanningInsights === "function") {
      _smgmtLoadPlanningInsights(orderedLabels);
    }
    if (typeof _smgmtLoadEstVsActual === "function") {
      _smgmtLoadEstVsActual(orderedLabels);
    }
    _smgmtLabelFilterRender(issues);
    _smgmtLabelFilterApply();
    _smgmtKbRestoreFocus();
    orderedLabels.forEach((lbl) => _smgmtApplySort(lbl));
    _smgmtFilterApply();
  }
  function _smgmtLabelFilterRender(issues) {
    _smgmtLastLabelIssues = issues || [];
    const row = document.getElementById("smgmt-label-filter-row");
    if (!row)
      return;
    const seen = /* @__PURE__ */ new Set();
    (issues || []).forEach((iss) => {
      (iss.labels || []).forEach((l) => {
        seen.add(l.name);
        if (l.color)
          _smgmtLabelColors[l.name] = "#" + l.color;
      });
    });
    const priority = _SMGMT_FILTER_PRIORITY.filter((n) => seen.has(n));
    const rest = [...seen].filter((n) => !_SMGMT_FILTER_PRIORITY.includes(n)).sort();
    const allLabels = [...priority, ...rest];
    if (allLabels.length === 0) {
      row.classList.add("is-empty");
      row.innerHTML = "";
      return;
    }
    const _SMGMT_LABEL_VISIBLE = 5;
    const expanded = row.dataset.expanded === "true";
    const visible = expanded ? allLabels : allLabels.slice(0, _SMGMT_LABEL_VISIBLE);
    const hidden = allLabels.length - _SMGMT_LABEL_VISIBLE;
    row.classList.remove("is-empty");
    row.innerHTML = visible.map((name) => {
      const active = !_smgmtDeactivatedLabels.has(name);
      const color = _smgmtLabelColors[name] || "var(--text-muted)";
      return `<button class="smgmt-lf-chip ${active ? "is-active" : "is-inactive"}"
               data-label="${escHtml(name)}"
               aria-pressed="${active}"
               title="${active ? "Hide" : "Show"} tickets labeled &quot;${escHtml(name)}&quot;"
               onclick="_smgmtLabelFilterToggle('${escHtml(name)}')">
              <span class="smgmt-lf-chip-dot" style="background:${color}"></span>
              ${escHtml(name)}
            </button>`;
    }).join("") + (hidden > 0 && !expanded ? `<button class="smgmt-lf-show-more" onclick="_smgmtLabelFilterToggleExpand(true)">+${hidden} more</button>` : hidden > 0 && expanded ? `<button class="smgmt-lf-show-more" onclick="_smgmtLabelFilterToggleExpand(false)">Show less</button>` : "");
  }
  function _smgmtLabelFilterApply() {
    if (_smgmtDeactivatedLabels.size === 0) {
      document.querySelectorAll(".smgmt-ticket[data-labels]").forEach((el) => {
        el.style.display = "";
      });
      return;
    }
    document.querySelectorAll(".smgmt-ticket[data-labels]").forEach((el) => {
      const raw = el.getAttribute("data-labels") || "";
      const ticketLabels = raw ? raw.split(",") : [];
      if (ticketLabels.length === 0) {
        el.style.display = "";
        return;
      }
      const allDeactivated = ticketLabels.every(
        (n) => _smgmtDeactivatedLabels.has(n)
      );
      el.style.display = allDeactivated ? "none" : "";
    });
  }
  function _smgmtCardBucket(label, planStates) {
    const aggBuckets = _smgmtData && _smgmtData._aggregateBuckets;
    if (aggBuckets && label in aggBuckets) {
      if (_smgmtRunningLabels.has(label))
        return "running";
      const inLingerAgg = typeof _smgmtIsLinger === "function" && _smgmtIsLinger(label);
      if (inLingerAgg && !(_smgmtData.sprint_has_run || {})[label])
        return "running";
      const b = aggBuckets[label];
      if (b === "running" || b === "needs_rework" || b === "ready_to_merge" || b === "draft") {
        return b;
      }
    }
    if (_smgmtRunningLabels.has(label))
      return "running";
    const inLinger = typeof _smgmtIsLinger === "function" && _smgmtIsLinger(label);
    const outcome = _smgmtOutcomeCache[label] || null;
    const hasRun = _smgmtHasLedgerRun(label);
    if (inLinger && !hasRun)
      return "running";
    if (hasRun && outcome && typeof _smgmtStateMeta === "function") {
      const meta = _smgmtStateMeta(outcome, (outcome.issues || []).length);
      const st = meta.state;
      if (st === "ready_to_merge" || st === "completed")
        return "ready_to_merge";
      if (st === "needs_rework" || st === "partial_finished")
        return "needs_rework";
    }
    if (hasRun && _smgmtFinishedLabels && _smgmtFinishedLabels.has(label)) {
      return "ready_to_merge";
    }
    if (hasRun && outcome) {
      const lc = (outcome.lifecycle || "").toLowerCase();
      if (lc === "ready_to_merge")
        return "ready_to_merge";
      if (lc === "needs_rework" || lc === "partial_finished")
        return "needs_rework";
    }
    if (hasRun && !outcome && inLinger)
      return "running";
    const ps = ((planStates || {})[label] || "").toLowerCase();
    if (hasRun && ["draft", "planned", "planning"].includes(ps))
      return "draft";
    return "draft";
  }
  function _smgmtHasLedgerRun(label) {
    return Boolean((_smgmtData?.sprint_has_run || {})[label]);
  }
  async function _smgmtFetchMissingOutcomes(orderedLabels, _bySprint) {
    const repo = _smgmtRepo();
    if (!repo)
      return;
    for (const label of orderedLabels) {
      if (_smgmtRunningLabels.has(label))
        continue;
      if (_smgmtOutcomeCache[label] !== void 0)
        continue;
      const card = _smgmtAggregateCards && _smgmtAggregateCards[label];
      if (!card || card.outcome == null)
        continue;
      const outcome = card.outcome;
      _smgmtOutcomeCache[label] = outcome;
      const isAncestor = _smgmtResolvedAncestors.has(label);
      if (isAncestor) {
        _smgmtUpdateAncestorRow(label, outcome);
      } else {
        _smgmtInjectOutcomeBand(label, outcome);
      }
    }
  }
  async function _smgmtLoadEstimates(orderedLabels, bySprint) {
    const repo = _smgmtRepo();
    if (!repo)
      return;
    await Promise.all(
      orderedLabels.map(async (label) => {
        const tickets = bySprint[label] || [];
        if (tickets.length === 0)
          return;
        for (const t of tickets)
          _smgmtTicketToSprint[t.number] = label;
        const card = _smgmtAggregateCards && _smgmtAggregateCards[label];
        if (!card)
          return;
        const estEl = document.getElementById(`smgmt-est-${label}`);
        if (estEl && card.estimate_hours != null) {
          const h = card.estimate_hours;
          const display = Number.isInteger(h) ? `${h}h` : `${parseFloat(h.toFixed(1))}h`;
          estEl.textContent = `${display} estimated`;
        }
        _smgmtSetSprintTokenEl(label, {});
      })
    );
  }
  async function _smgmtLoadConflicts(orderedLabels, bySprint) {
    const repo = _smgmtRepo();
    if (!repo)
      return;
    await Promise.all(
      orderedLabels.map(async (label) => {
        if (_smgmtRunningLabels.has(label))
          return;
        if (_smgmtFinishedLabels.has(label))
          return;
        const card = _smgmtAggregateCards && _smgmtAggregateCards[label];
        if (!card || !card.conflicts)
          return;
        const tickets = bySprint[label] || [];
        const pending = tickets.filter(
          (t) => (t.status || "backlog") === "backlog"
        );
        if (pending.length < 2)
          return;
        for (const t of pending)
          delete _smgmtConflictsByIssue[t.number];
        for (const c of card.conflicts.conflicts || []) {
          if (!_smgmtConflictsByIssue[c.ticket1_id])
            _smgmtConflictsByIssue[c.ticket1_id] = [];
          if (!_smgmtConflictsByIssue[c.ticket2_id])
            _smgmtConflictsByIssue[c.ticket2_id] = [];
          _smgmtConflictsByIssue[c.ticket1_id].push({
            partnerId: c.ticket2_id,
            partnerTitle: c.ticket2_title,
            sharedFiles: c.shared_files
          });
          _smgmtConflictsByIssue[c.ticket2_id].push({
            partnerId: c.ticket1_id,
            partnerTitle: c.ticket1_title,
            sharedFiles: c.shared_files
          });
        }
        for (const t of pending)
          _smgmtUpdateConflictBadge(t.number);
      })
    );
  }
  async function _smgmtLoadDepOrder(orderedLabels, bySprint) {
    const repo = _smgmtRepo();
    if (!repo)
      return;
    await Promise.all(
      orderedLabels.map(async (label) => {
        if (_smgmtRunningLabels.has(label))
          return;
        if (_smgmtFinishedLabels.has(label))
          return;
        const card = _smgmtAggregateCards && _smgmtAggregateCards[label];
        if (!card || !card.dep_order)
          return;
        const tickets = bySprint[label] || [];
        const pending = tickets.filter(
          (t) => (t.status || "backlog") === "backlog"
        );
        if (pending.length < 2)
          return;
        const depData = card.dep_order;
        for (const t of pending)
          delete _smgmtDepOrderByIssue[t.number];
        if (depData.has_cycle) {
          const cycleSet = new Set((depData.in_cycle_tickets || []).map(String));
          for (const t of pending) {
            if (cycleSet.has(String(t.number))) {
              _smgmtDepOrderByIssue[t.number] = {
                upstream: [],
                downstream: [],
                inCycle: true
              };
            }
          }
        } else {
          for (const [idStr, hint] of Object.entries(depData.dep_hints || {})) {
            const num2 = parseInt(idStr, 10);
            _smgmtDepOrderByIssue[num2] = {
              upstream: hint.upstream || [],
              downstream: hint.downstream || [],
              inCycle: false
            };
          }
        }
        for (const t of pending)
          _smgmtUpdateDepOrderBadge(t.number);
      })
    );
  }
  async function _smgmtLoadGoals(orderedLabels) {
    const repo = _smgmtRepo();
    if (!repo)
      return;
    for (const label of orderedLabels) {
      const goalEl = document.getElementById(`smgmt-goal-${label}`);
      if (!goalEl)
        continue;
      const card = _smgmtAggregateCards && _smgmtAggregateCards[label];
      if (!card)
        continue;
      const goal = (card.goal || "").trim();
      if (goalEl.tagName === "INPUT" || goalEl.tagName === "TEXTAREA") {
        if (goal)
          goalEl.value = goal;
      } else if (goal) {
        goalEl.textContent = goal;
        goalEl.title = goal;
        goalEl.style.display = "";
      }
    }
  }
  function _smgmtOutcomeBandHtml(label, outcome) {
    const st = outcome.sprint_status;
    const paneState = outcome.state || "";
    const c = outcome.counts || {};
    const dur = _fmtWallClock(outcome.wall_clock_secs);
    const ts = outcome.ended_at ? st === "completed" ? `ended ${outcome.ended_at}` : `stopped ${outcome.ended_at}` : "";
    const issues = outcome.issues || [];
    let segBarHtml = "";
    if (issues.length > 0) {
      const blocks = issues.map((iss) => {
        const o = iss.outcome || "skipped";
        let blockClass = "seg-pending";
        if (o === "done")
          blockClass = "seg-done";
        else if (o === "failed")
          blockClass = "seg-failed";
        else if (o === "skipped")
          blockClass = "seg-skipped";
        return `<div class="seg-block ${blockClass}"></div>`;
      }).join("");
      segBarHtml = `<div class="smgmt-seg-bar">${blocks}</div>`;
    }
    let linksHtml = "";
    if (paneState === "completed" || st === "completed") {
      const prNum = outcome.pr_number;
      const prUrl = outcome.pr_url;
      const sumNum = outcome.summary_issue_num;
      const sumUrl = outcome.summary_issue_url;
      const prLink = prNum && prUrl ? `<a href="${escHtml(prUrl)}" target="_blank" rel="noopener" class="oc-pr-link"><i class="ti ti-git-pull-request"></i> PR #${prNum}</a>` : "";
      const sumLink = sumNum && sumUrl ? `<a href="${escHtml(sumUrl)}" target="_blank" rel="noopener" class="oc-summary-link"><i class="ti ti-file-description"></i> #${sumNum} Sprint Summary</a>` : sumNum ? `<span class="oc-summary-link"><i class="ti ti-file-description"></i> #${sumNum} Sprint Summary</span>` : "";
      if (prLink || sumLink) {
        linksHtml = `<div class="oc-band-links">${prLink}${sumLink}</div>`;
      }
    }
    return `<div class="smgmt-outcome-band ${escHtml(st || "")}">
    <div class="smgmt-outcome-stat"><span class="onum green">${c.done || 0}</span><span class="olbl">Completed</span></div>
    <div class="smgmt-outcome-stat"><span class="onum ${c.failed ? "red" : "muted"}">${c.failed || 0}</span><span class="olbl">Failed</span></div>
    <div class="smgmt-outcome-stat"><span class="onum muted">${c.skipped || 0}</span><span class="olbl">Skipped</span></div>
    <span class="oc-spacer"></span>
    ${segBarHtml}
    <div class="smgmt-outcome-dur"><i class="ti ti-clock" style="vertical-align:-1px;"></i> ${escHtml(dur)}${ts ? " \xB7 " + escHtml(ts) : ""}</div>
    ${linksHtml}
  </div>`;
  }
  function _smgmtOutcomeTicketListHtml(issues, label, repo) {
    if (!issues || issues.length === 0)
      return "";
    const safeLabel = label ? escHtml(label) : "";
    const safeRepo = repo ? escHtml(repo) : "";
    return issues.map((iss) => {
      const o = iss.outcome || "skipped";
      let circle = "";
      if (o === "done")
        circle = '<div class="smgmt-ticket-circle done">\u2713</div>';
      else if (o === "failed")
        circle = '<div class="smgmt-ticket-circle failed">\u2715</div>';
      else
        circle = '<div class="smgmt-ticket-circle skipped">\u2212</div>';
      const elapsed = `<span class="smgmt-ticket-elapsed">${escHtml(_fmtElapsed(iss.elapsed_secs))}</span>`;
      const rejLabel = o === "failed" ? '<span class="smgmt-lbl-rejected">TESTER REJECTED</span>' : "";
      const viewLogBtn = safeLabel && safeRepo ? `<button class="btn-view-log" title="View issue log" aria-label="View issue log"
              onclick="event.stopPropagation();openLvIssueLog(${iss.number},'${safeLabel}','${safeRepo}')">
           <i class="ti ti-file-text"></i></button>` : "";
      return `<div class="smgmt-ticket" data-issue="${iss.number}" data-labels="" draggable="false">
      ${circle}
      <a class="smgmt-ticket-num" href="${safeRepo ? `https://github.com/${safeRepo}/issues/${iss.number}` : "#"}" target="_blank" rel="noopener">#${iss.number}</a>
      <span class="smgmt-ticket-title" title="${escHtml(iss.title)}">${escHtml(iss.title)}</span>
      ${rejLabel}
      ${viewLogBtn}
      ${elapsed}
      <button class="t-details-btn" onclick="event.stopPropagation();toggleTicketRow('${safeLabel}',${iss.number})">
        <span class="t-dbtn-label">Details</span> <span id="caret-${safeLabel}-${iss.number}">\u25BC</span>
      </button>
    </div>
    <div class="ticket-expand" id="ex-${safeLabel}-${iss.number}" style="display:none">
      <div class="ex-row">
        <span class="ex-label">Conflicts</span>
        <span class="ex-conflicts-val">-</span>
      </div>
      <div class="ex-row">
        <span class="ex-label">Execution</span>
        <span class="ex-exec-val">-</span>
      </div>
      <div class="ex-actions">
        <button class="ex-btn" onclick="event.stopPropagation();_smgmtReEstimate(${iss.number},this)"><i class="ti ti-sparkles" style="font-size:12px"></i> Re-estimate</button>
        <button class="ex-btn" onclick="event.stopPropagation();_smgmtRowMenuOpen(event,${iss.number},'${safeLabel}',false)"><i class="ti ti-arrow-right" style="font-size:12px"></i> Move to sprint</button>
        <button class="ex-btn ex-btn-danger" onclick="event.stopPropagation();_smgmtCloseIssueOpen(${iss.number})"><i class="ti ti-x" style="font-size:12px"></i> Close ticket</button>
      </div>
    </div>`;
    }).join("");
  }
  async function _smgmtLoadFinishCards() {
    const repo = _smgmtRepo();
    if (!repo || !_smgmtData)
      return;
    if (_smgmtAggregateCards) {
      for (const [label, card] of Object.entries(_smgmtAggregateCards)) {
        if (!card || !card.finish_card)
          continue;
        const cardData = card.finish_card;
        if (cardData.state === "no_data")
          continue;
        const branchData = card.branch_status || { exists: false };
        _smgmtFinishCards[label] = { card: cardData, branch: branchData };
        _smgmtRenderFinishCard(label, cardData, branchData, repo);
      }
      return;
    }
    const order = _smgmtData.order && _smgmtData.order.length ? _smgmtData.order : (_smgmtData.sprints || []).map((n) => `sprint-${n}`);
    await Promise.allSettled(
      order.map(async (label) => {
        try {
          const [cardRes, branchRes] = await Promise.all([
            fetch(
              `/api/sprints/${encodeURIComponent(label)}/finish-card?project=${encodeURIComponent(repo)}`
            ),
            fetch(
              `/api/sprints/${encodeURIComponent(label)}/branch-status?project=${encodeURIComponent(repo)}`
            ).catch(() => null)
          ]);
          if (!cardRes.ok) {
            console.warn(
              `finish-card: unexpected ${cardRes.status} for ${label}`
            );
            return;
          }
          const cardData = await cardRes.json();
          if (cardData.state === "no_data")
            return;
          const branchData = branchRes && branchRes.ok ? await branchRes.json() : { exists: false };
          _smgmtFinishCards[label] = { card: cardData, branch: branchData };
          _smgmtRenderFinishCard(label, cardData, branchData, repo);
        } catch (e) {
          console.warn("finish-card load error for", label, e);
        }
      })
    );
  }
  function _smgmtRenderFinishCard(label, cardData, branchData, repo) {
    if (branchData && branchData.pr_url && branchData.pr_number) {
      const sprintCard = document.getElementById(`smgmt-card-${label}`);
      if (sprintCard) {
        let linksEl = sprintCard.querySelector(".oc-band-links");
        if (!linksEl) {
          const band = sprintCard.querySelector(".smgmt-outcome-band");
          if (band) {
            linksEl = document.createElement("div");
            linksEl.className = "oc-band-links";
            band.appendChild(linksEl);
          }
        }
        if (linksEl && !linksEl.querySelector(".oc-pr-link")) {
          const prLink = document.createElement("a");
          prLink.href = branchData.pr_url;
          prLink.target = "_blank";
          prLink.rel = "noopener";
          prLink.className = "oc-pr-link";
          prLink.innerHTML = `<i class="ti ti-git-pull-request"></i> PR #${branchData.pr_number}`;
          linksEl.insertBefore(prLink, linksEl.firstChild);
        }
      }
    }
    if (cardData.state === "no_data")
      return;
    const cardEl = document.getElementById(`smgmt-finish-card-${label}`);
    const blockEl = document.getElementById(`smgmt-card-${label}`);
    if (!cardEl || !blockEl)
      return;
    const isFinished = cardData.state === "completed" || cardData.state === "has_rework";
    const hasPr = !!(branchData && branchData.pr_url);
    const hasSummary = !!cardData.summary_issue_num;
    if (isFinished && !(hasPr && hasSummary)) {
      cardEl.style.display = "none";
      return;
    }
    cardEl.style.display = "";
    cardEl.className = `smgmt-finish-card sfc-${cardData.state}`;
    cardEl.innerHTML = _smgmtFinishCardInnerHtml(cardData, branchData, repo);
    blockEl.classList.add("smgmt-has-card");
  }
  function _smgmtFinishCardInnerHtml(cardData, branchData, repo) {
    const state = cardData.state;
    const n = cardData.sprint_number;
    const branchName = `sprint/sprint-${n}`;
    const branchUrl = `https://github.com/${escHtml(repo)}/tree/${branchName}`;
    const branchLink = branchData && branchData.exists ? `<a href="${branchUrl}" target="_blank" rel="noopener" class="sfc-branch-link"><i class="ti ti-git-branch"></i> ${escHtml(branchName)}</a>` : `<a href="${branchUrl}" target="_blank" rel="noopener" class="sfc-branch-link sfc-branch-link--warn" title="Could not verify branch exists on GitHub"><i class="ti ti-alert-triangle"></i> ${escHtml(branchName)}</a>`;
    if (state === "running")
      return _sfcRunningHtml(cardData, branchLink, n);
    if (state === "completed")
      return _sfcCompletedHtml(cardData, branchLink, n, branchData);
    if (state === "has_rework" || state === "cancelled") {
      return _sfcHasReworkHtml(cardData, branchLink, n, branchData);
    }
    return "";
  }
  var _NON_DISPATCHABLE_LABELS = /* @__PURE__ */ new Set(["UAT", "UAT-approved", "released"]);
  function _smgmtCardActionBtnHtml(label, {
    isRunning,
    isLinger,
    isHasRework,
    isPostRun,
    rerunInto,
    rerunChildDisplay,
    canRun,
    tickets
  } = {}) {
    if (isRunning || isLinger)
      return "";
    if (isHasRework || isPostRun)
      return "";
    if (_smgmtSignoffState(label) === "pending")
      return _smgmtSignoffActionsHtml(label);
    if (_smgmtAnySprintRunning) {
      return `<button class="smgmt-run-btn smgmt-run-btn--blocked"
                  title="Another sprint is running"
                  onclick="smgmtRunBlockedToast()">
                  <i class="ti ti-player-play"></i> Run Sprint</button>`;
    }
    const runDisabled = !canRun ? "disabled" : "";
    const runTitle = !canRun ? 'title="No dispatchable tickets. Remaining items are already SIT/UAT or in progress"' : "";
    return `<button class="smgmt-run-btn" ${runDisabled} ${runTitle}
                  onclick="smgmtRunSprint('${escHtml(label)}')">
                  <i class="ti ti-player-play"></i> Run Sprint</button>`;
  }
  function _smgmtHasDispatchableTickets(tickets) {
    return tickets.some((t) => {
      const names = (t.labels || []).map((l) => l.name);
      return !names.some((n) => _NON_DISPATCHABLE_LABELS.has(n));
    });
  }
  function _smgmtCardHtml(label, n, tickets, outcome, isNext, parent, finished) {
    const isRunning = _smgmtRunningLabels.has(label);
    const isLinger = false;
    const isRunningView = isRunning || isLinger;
    let isCollapsed = isRunning;
    try {
      const _pref = localStorage.getItem("sprintColumn_" + label + "_collapsed");
      if (_pref === "1")
        isCollapsed = true;
      else if (_pref === "0")
        isCollapsed = false;
    } catch (_) {
    }
    const planState = ((_smgmtData && _smgmtData.sprint_plan_states || {})[label] || "").toLowerCase();
    const planBlocksPostRun = ["planned", "draft", "planning"].includes(
      planState
    );
    const outcomeLifecycle = (outcome && outcome.lifecycle || "").toLowerCase();
    const outcomeState = outcome && (outcome.state || (outcome.sprint_status === "completed" ? "completed" : null));
    const hasLedgerRun = _smgmtHasLedgerRun(label);
    const _badgeState = outcome && typeof _smgmtStateMeta === "function" ? _smgmtStateMeta(outcome, (outcome.issues || []).length).state || "" : "";
    const isHasRework = hasLedgerRun && (outcomeLifecycle === "needs_rework" || _badgeState === "needs_rework" || outcomeState === "has_rework" || outcomeState === "cancelled");
    const isReadyToMerge = hasLedgerRun && _badgeState !== "needs_rework" && (outcomeLifecycle === "ready_to_merge" || outcomeLifecycle === "completed" && outcomeState === "completed");
    const isAwaitingMerge = isReadyToMerge || finished && !isRunning && !isHasRework && !planBlocksPostRun;
    const showRunningChrome = isRunningView && !isAwaitingMerge;
    const isPostRun = !isRunningView && !planBlocksPostRun && hasLedgerRun;
    const canRun = _smgmtHasDispatchableTickets(tickets || []);
    const runBtnHtml = !isRunning && !isLinger && !isHasRework && !isPostRun && !finished ? _smgmtCardActionBtnHtml(label, {
      isRunning,
      isLinger,
      isHasRework,
      isPostRun,
      canRun,
      tickets
    }) : "";
    const preflightBtn = !isRunning && !isLinger && !isHasRework && !isPostRun && !finished ? `<button class="smgmt-preflight-warnings-btn" type="button"
              title="View preflight warnings for this sprint"
              onclick="smgmtOpenPreflightWarnings('${escHtml(label)}')">
         <i class="ti ti-alert-circle"></i> Preflight</button>` : "";
    const actionBtn = `${runBtnHtml}${preflightBtn}`;
    const isOutcomeCompleted = isReadyToMerge || isHasRework || outcomeState === "completed";
    const finishHidden = isOutcomeCompleted || isPostRun && !outcome ? "" : "hidden";
    const finishDisabled = isReadyToMerge && tickets.length === 0 ? "disabled" : "";
    let outcomeBandHtml = "";
    let outcomeCardClass = "";
    let outcomeBadgeHtml = "";
    let headerMetaHtml = "";
    let ticketsContainerHtml = "";
    let rollupItems = tickets;
    if (outcome && (outcome.sprint_status || outcome.state) && !planBlocksPostRun) {
      const meta = _smgmtStateMeta(outcome, (outcome.issues || []).length);
      outcomeCardClass = " " + meta.cardClass;
      outcomeBadgeHtml = `<span class="smgmt-state-badge ${meta.badgeCls}">${escHtml(meta.badge)}</span>`;
      if (meta.state === "needs_rework") {
        const _metaSecs = outcome.wall_clock_secs;
        const _metaStopped = outcome.ended_at ? _fmtStoppedAt(outcome.ended_at) : null;
        const _metaParts = [];
        if (_metaSecs != null)
          _metaParts.push(_fmtRunningTime(_metaSecs));
        if (_metaStopped)
          _metaParts.push(`stopped ${_metaStopped}`);
        if (_metaParts.length)
          headerMetaHtml = `<span class="smgmt-sprint-meta">${escHtml(_metaParts.join(" \xB7 "))}</span>`;
        const _elapsedByNum = {};
        if (outcome.issues) {
          for (const _oi of outcome.issues) {
            if (_oi.elapsed_secs != null)
              _elapsedByNum[_oi.number] = _oi.elapsed_secs;
          }
        }
        ticketsContainerHtml = tickets.length > 0 ? tickets.map(
          (t) => _smgmtTicketRowHtml(t, label, _elapsedByNum[t.number] ?? null)
        ).join("") : "";
        if (tickets.length === 0 && (outcome.issues || []).length > 0) {
          rollupItems = outcome.issues.map((i) => ({ number: i.number }));
        }
      } else {
        outcomeBandHtml = _smgmtOutcomeBandHtml(label, outcome);
        const _movedToChild = /* @__PURE__ */ new Set();
        try {
          Object.keys(_smgmtBySprint || {}).forEach((cl) => {
            if (cl !== label && cl.startsWith(label + ".")) {
              (_smgmtBySprint[cl] || []).forEach(
                (t) => _movedToChild.add(t.number)
              );
            }
          });
        } catch (_) {
        }
        const issueList = (outcome.issues || []).filter(
          (i) => !_movedToChild.has(i.number)
        );
        ticketsContainerHtml = _smgmtOutcomeTicketListHtml(
          issueList,
          label,
          _smgmtRepo()
        );
        rollupItems = issueList.map((i) => ({ number: i.number }));
      }
    } else if (isRunningView) {
      ticketsContainerHtml = _smgmtRunningTicketRowsHtml(label, tickets);
    } else {
      ticketsContainerHtml = tickets.length > 0 ? tickets.map((t) => _smgmtTicketRowHtml(t, label)).join("") : "";
      if (finished) {
        outcomeBadgeHtml = `<span class="smgmt-state-badge state-finished">READY TO MERGE</span>`;
      }
    }
    const summaryHtml = `<div class="sc-budget-section">
    <div class="sc-budget-head">
      <span class="sc-budget-eyebrow">SPRINT BUDGET</span>
      <span class="sc-budget-forecast" id="sc-budget-forecast-${escHtml(label)}"></span>
    </div>
    <div class="cap" id="smgmt-cap-${escHtml(label)}"></div>
    <div class="smgmt-sprint-goal-text" id="smgmt-goal-${escHtml(label)}" style="display:none"></div>
  </div>
  <div class="sc-preview-slot" id="sc-preview-${escHtml(label)}"></div>
  <div class="pi-stale-slot" id="pi-stale-${escHtml(label)}"></div>
  <div class="pi-ev-slot" id="pi-ev-${escHtml(label)}"></div>`;
    const logHtml = "";
    const cancelBannerHtml = "";
    const plannedBadge = !finished && !isPostRun && !outcomeBadgeHtml && !isRunningView ? '<span class="sc-draft-badge">DRAFT</span>' : "";
    const signoffBadge = _smgmtSignoffBadgeHtml(label);
    const blockedHint = "";
    const parentLineage = parent ? `<span class="smgmt-sprint-lineage" title="Child sprint spawned from ${escHtml(parent)}">\u2190 from ${escHtml(sprintLabelDisplay(parent))}</span>` : "";
    const live = isRunningView ? (typeof _smgmtLingerLive === "function" ? _smgmtLingerLive(label) : null) || _smgmtLiveCache[label] || null : null;
    const runningComplete = live ? (live.done_count || 0) + (live.failed_count || 0) + (live.skipped_count || 0) : 0;
    const runningTotal = live ? live.total_count || tickets.length : tickets.length;
    const runningRatio = runningTotal > 0 ? `${runningComplete}/${runningTotal}` : "-";
    const runningElapsed = live && live.time_spent_sec > 0 ? `<span class="smgmt-sprint-meta" id="smgmt-elapsed-${escHtml(label)}">elapsed ${_fmtRunningTime(live.time_spent_sec)}</span>` : `<span class="smgmt-sprint-meta" id="smgmt-elapsed-${escHtml(label)}"></span>`;
    const runningBadgeHtml = showRunningChrome ? `<span class="smgmt-running-badge" id="smgmt-running-badge-${escHtml(label)}"><span class="smgmt-running-badge-dot"></span>${isLinger ? "done" : runningRatio}</span>` : "";
    const runningStripeHtml = showRunningChrome ? '<div class="smgmt-running-stripe"></div>' : "";
    const runningClass = isRunning ? " smgmt-running" : isLinger && !isAwaitingMerge ? " smgmt-linger" : "";
    const collapsedClass = isCollapsed ? " smgmt-collapsed" : "";
    const collapseLabel = (isCollapsed ? "Expand " : "Collapse ") + escHtml(sprintLabelDisplay(label));
    const showDagOrderBtn = !isRunningView && !isPostRun && !finished && ["planned", "draft", "planning"].includes(planState);
    const cachedDagData = showDagOrderBtn ? typeof _smgmtDagDataCache !== "undefined" ? _smgmtDagDataCache[label] : null : null;
    const dagHasLevels = cachedDagData && (cachedDagData.levels || []).length > 0;
    const dagHasCycles = cachedDagData && (cachedDagData.cycles || []).length > 0;
    const dagOrderBtnDisabled = !dagHasLevels || dagHasCycles ? "disabled" : "";
    const dagOrderBtnTitle = dagHasCycles ? "Apply DAG Order (disabled: circular dependencies detected)" : !dagHasLevels ? "Apply DAG Order (loading DAG preview\u2026)" : cachedDagData && cachedDagData.partial ? "Apply DAG Order (partial preview: some tickets not estimated)" : "Apply DAG Order";
    const dagOrderBtn = showDagOrderBtn ? `<button class="smgmt-dag-order-btn" id="dag-order-btn-${escHtml(label)}"
               ${dagOrderBtnDisabled}
               title="${escHtml(dagOrderBtnTitle)}"
               onclick="smgmtApplyDagOrder('${escHtml(label)}')">
         <i class="ti ti-sort-ascending-2"></i> Apply DAG Order</button>` : "";
    const isStaleNoTickets = !isRunning && !!(_smgmtData && _smgmtData._staleNoTicketLabels instanceof Set && _smgmtData._staleNoTicketLabels.has(label));
    const staleNoticeHtml = isStaleNoTickets ? `<span class="smgmt-stale-no-tickets-notice" title="No open tickets remain on this sprint"><i class="ti ti-alert-circle"></i> stale: no tickets</span>` : "";
    return `
    <div class="smgmt-sprint-card sc-v5${outcomeCardClass}${runningClass}${collapsedClass}" id="smgmt-card-${escHtml(label)}">
      ${runningStripeHtml}
      <div class="sc-header smgmt-sprint-header">
        <div class="smgmt-sprint-header-left sc-header-left">
          <button class="smgmt-collapse-btn" id="smgmt-collapse-btn-${escHtml(label)}"
                  onclick="smgmtToggleCollapse('${escHtml(label)}')"
                  aria-label="${collapseLabel}"
                  title="${collapseLabel}"
                  onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();smgmtToggleCollapse('${escHtml(label)}');}">
            <i class="ti ti-chevron-down"></i></button>
          <span class="smgmt-sprint-name sc-name">${escHtml(sprintLabelDisplay(label))}</span>
          ${parentLineage}
          ${runningBadgeHtml}
          ${showRunningChrome ? `<button type="button" class="smgmt-running-link" title="Open in the Running pane" onclick="event.stopPropagation();_smgmtShowSubView('running')"><i class="ti ti-player-play"></i> Open in Running</button>` : ""}
          ${plannedBadge}
          ${signoffBadge}
          ${outcomeBadgeHtml}
          ${headerMetaHtml}
          <span class="sc-meta smgmt-sprint-count" id="smgmt-col-rollup-${escHtml(label)}">${_smgmtRollupText(rollupItems)}</span>
        </div>
        <div class="smgmt-sprint-header-right sc-header-right">
          <button class="smgmt-delete-btn"
                  aria-label="Delete sprint"
                  title="Delete sprint"
                  onclick="smgmtDeleteSprint('${escHtml(label)}')">
            <i class="ti ti-trash"></i></button>
          ${dagOrderBtn}
          ${isStaleNoTickets ? staleNoticeHtml : `${actionBtn}
          ${blockedHint}
          ${isRunning ? runningElapsed : ""}
          ${isRunning ? "" : `<button class="smgmt-reconcile-btn sc-merge-link" type="button"
                  title="Reconcile this sprint's DB state against GitHub truth"
                  onclick="event.stopPropagation();smgmtReconcileSprint('${escHtml(label)}')">
            <i class="ti ti-refresh"></i> Reconcile</button>`}
          ${!isRunning && tickets.some((t) => t.status === "uat") ? `<button class="smgmt-uat-signoff-btn sc-merge-link" type="button"
                  title="Close all UAT tickets for this sprint"
                  onclick="event.stopPropagation();smgmtUatSignoffSprint('${escHtml(label)}')">
            <i class="ti ti-circle-check"></i> Sign off UAT</button>` : ""}
          <button class="smgmt-finish-btn sc-merge-link ${finishHidden}" ${finishDisabled}
                  title="${finishDisabled ? "No open tickets" : "Merge sprint"}"
                  onclick="smgmtFinishSprint('${escHtml(label)}')">
            <i class="ti ti-flag-check"></i> Merge Sprint</button>`}
        </div>
      </div>
      ${function() {
      const _ss = _smgmtCardStatusSentence(label, {
        isRunning,
        isLinger,
        isHasRework,
        isReadyToMerge,
        isAwaitingMerge,
        planState,
        outcome,
        tickets,
        parent,
        isPostRun,
        isRunningView
      });
      if (!_ss)
        return "";
      return `<div class="sc-status-line"><i class="ti ti-clock sc-status-icon" aria-hidden="true"></i><span>${escHtml(_ss)}</span></div>`;
    }()}
      ${cancelBannerHtml}
      ${outcomeBandHtml}
      ${summaryHtml}
      <div class="smgmt-sprint-tickets sc-tickets" id="smgmt-tickets-${escHtml(label)}">
        ${ticketsContainerHtml}
      </div>
      ${logHtml}
    </div>`;
  }
  function _smgmtRunningTicketRowsHtml(label, tickets) {
    const live = _smgmtLiveCache[label] || null;
    const currentTicket = live ? live.current_ticket : null;
    const liveIssues = live && live.issues && live.issues.length > 0 ? live.issues : [];
    const liveByNum = {};
    liveIssues.forEach((i) => {
      liveByNum[i.number] = i;
    });
    const sourceTickets = (liveIssues.length > 0 ? liveIssues : tickets).slice().sort((a, b) => (a.dispatch_level || 0) - (b.dispatch_level || 0));
    const cardRepo = _smgmtRepo();
    if (sourceTickets.length === 0) {
      return "";
    }
    let prevLevel = 0;
    return sourceTickets.map((t) => {
      const liveIss = liveByNum[t.number];
      const liveStatus = liveIss ? liveIss.status : null;
      const agentStatus = liveIss ? liveIss.agent_status : null;
      const ticketLevel = liveIss && liveIss.dispatch_level || t.dispatch_level || 0;
      let sepHtml = "";
      if (ticketLevel > 0 && ticketLevel > prevLevel) {
        sepHtml = `<div class="level-sep">
        <span class="level-sep-num">Level ${ticketLevel}</span>
        <span class="level-sep-desc">\xB7 runs after level ${prevLevel} completes</span>
      </div>`;
      }
      if (ticketLevel > 0)
        prevLevel = ticketLevel;
      const isActiveAgent = agentStatus && (agentStatus.endsWith("_running") || agentStatus.endsWith("_dispatched"));
      let indicator = "";
      if (liveStatus === "done") {
        indicator = '<div class="smgmt-ticket-indicator"><div class="circle-done">&#10003;</div></div>';
      } else if (agentStatus === "failed" || liveStatus === "skipped") {
        indicator = '<div class="smgmt-ticket-indicator"><div class="circle-failed">&#10005;</div></div>';
      } else if (liveStatus === "in-progress" || isActiveAgent || currentTicket && t.number === currentTicket.number) {
        indicator = '<div class="smgmt-ticket-indicator"><div class="ring"></div></div>';
      } else {
        indicator = '<div class="smgmt-ticket-indicator"><div class="circle-pending"></div></div>';
      }
      const issueUrl = t.url || (cardRepo ? `https://github.com/${cardRepo}/issues/${t.number}` : "#");
      const sizeVal = liveIss && liveIss.size || t.size || "";
      const sizePillHtml = sizeVal ? `<span class="smgmt-ticket-size-pill" title="\u2248${liveIss && liveIss.minutes || _sizeMinutes(sizeVal)} min">${escHtml(sizeVal)}</span>` : "";
      const runSizeAttr = sizeVal ? ` data-size="${escHtml(sizeVal)}"` : "";
      const agentTagHtml = liveIss && liveIss.agent ? `<span class="smgmt-ticket-agent-tag ${_smgmtAgentTagClass(liveIss.agent)}">${escHtml(liveIss.agent.toUpperCase())}</span>` : "";
      const elapsedStr = liveIss ? _fmtTicketElapsed(liveIss.elapsed_secs) : null;
      const elapsedHtml = elapsedStr ? `<span class="smgmt-ticket-elapsed">${elapsedStr}</span>` : "";
      const runTicketLabels = escHtml(
        (t.labels || []).map((l) => l.name).join(",")
      );
      return sepHtml + `<div class="smgmt-ticket" data-issue="${t.number}" data-labels="${runTicketLabels}" draggable="false"${runSizeAttr}>
      ${indicator}
      <a class="smgmt-ticket-num" href="${escHtml(issueUrl)}" target="_blank"
         rel="noopener">#${t.number}</a>
      <span class="smgmt-ticket-title" title="${escHtml(t.title)}">${escHtml(t.title)}</span>
      ${sizePillHtml}${agentTagHtml}${elapsedHtml}
    </div>`;
    }).join("");
  }
  function _smgmtRunningLevelText(live) {
    const levels = live && live.levels || [];
    if (levels.length > 1) {
      const active = levels.find((l) => l.state === "active");
      const cur = active ? active.level : levels[levels.length - 1].level;
      return `level ${cur} of ${levels.length}`;
    }
    const issues = live && live.issues || [];
    const levelNums = [...new Set(issues.map((i) => i.dispatch_level || 0 || 1))].filter((l) => l > 0).sort((a, b) => a - b);
    if (levelNums.length <= 1)
      return null;
    let current = levelNums[0];
    for (const lvl of levelNums) {
      const group = issues.filter((i) => (i.dispatch_level || 0 || 1) === lvl);
      const allDone = group.length > 0 && group.every(
        (i) => i.status === "done" || i.status === "skipped" || i.agent_status === "failed"
      );
      if (!allDone) {
        current = lvl;
        break;
      }
      current = lvl;
    }
    return `level ${current} of ${levelNums.length}`;
  }
  function _smgmtRunningBoardBannerHtml(label, tickets) {
    const isLinger = typeof _smgmtIsLinger === "function" && _smgmtIsLinger(label);
    const live = (typeof _smgmtLingerLive === "function" ? _smgmtLingerLive(label) : null) || _smgmtLiveCache[label] || null;
    const doneCount = live ? live.done_count || 0 : 0;
    const failedCount = live ? live.failed_count || 0 : 0;
    const skippedCount = live ? live.skipped_count || 0 : 0;
    const totalCount = live ? live.total_count || tickets.length : tickets.length;
    const completeCount = doneCount + failedCount + skippedCount;
    const timeSpentSec = live ? live.time_spent_sec || 0 : 0;
    const levelText = _smgmtRunningLevelText(live);
    const parts = [
      isLinger ? `${escHtml(sprintLabelDisplay(label))} finished (snapshot)` : `${escHtml(sprintLabelDisplay(label))} is running`,
      `${completeCount}/${totalCount} done`,
      timeSpentSec > 0 ? _fmtRunningTime(timeSpentSec) : null,
      levelText
    ].filter(Boolean);
    const safeLabel = escHtml(label);
    const lingerCls = isLinger ? " linger" : "";
    return `<div class="smgmt-board-running-banner${lingerCls}" id="smgmt-board-banner-${safeLabel}" data-label="${safeLabel}">
    <span class="smgmt-board-running-banner-dot" aria-hidden="true"></span>
    <span class="smgmt-board-running-banner-text" id="smgmt-board-banner-text-${safeLabel}">${parts.join(" \xB7 ")}</span>
    <button type="button" class="smgmt-board-running-banner-link"
            onclick="_smgmtShowSubView('running')">Watch in Running \u2192</button>
  </div>`;
  }
  function _smgmtBoardBannerPatch(label, live) {
    const textEl = document.getElementById(`smgmt-board-banner-text-${label}`);
    if (!textEl)
      return;
    const doneCount = live.done_count || 0;
    const failedCount = live.failed_count || 0;
    const skippedCount = live.skipped_count || 0;
    const totalCount = live.total_count || 0;
    const completeCount = doneCount + failedCount + skippedCount;
    const timeSpentSec = live.time_spent_sec || 0;
    const levelText = _smgmtRunningLevelText(live);
    const parts = [
      `${sprintLabelDisplay(label)} is running`,
      `${completeCount}/${totalCount} done`,
      timeSpentSec > 0 ? _fmtRunningTime(timeSpentSec) : null,
      levelText
    ].filter(Boolean);
    textEl.textContent = parts.join(" \xB7 ");
  }
  function _smgmtRunningCardHtml(label, n, tickets) {
    let isCollapsed = true;
    try {
      const _pref = localStorage.getItem("sprintColumn_" + label + "_collapsed");
      if (_pref === "0")
        isCollapsed = false;
      else if (_pref === "1")
        isCollapsed = true;
    } catch (_) {
    }
    const live = _smgmtLiveCache[label] || null;
    const doneCount = live ? live.done_count || 0 : 0;
    const failedCount = live ? live.failed_count || 0 : 0;
    const skippedCount = live ? live.skipped_count || 0 : 0;
    const totalCount = live ? live.total_count || tickets.length : tickets.length;
    const completeCount = doneCount + failedCount + skippedCount;
    const estRemMins = live ? live.est_remaining_minutes : null;
    const timeSpentSec = live ? live.time_spent_sec || 0 : 0;
    const currentTicket = live ? live.current_ticket : null;
    const recentLogLines = live ? live.recent_log_lines || [] : [];
    const liveIssues = live && live.issues && live.issues.length > 0 ? live.issues : [];
    const liveByNum = {};
    liveIssues.forEach((i) => {
      liveByNum[i.number] = i;
    });
    const sourceTickets = (liveIssues.length > 0 ? liveIssues : tickets).slice().sort((a, b) => (a.dispatch_level || 0) - (b.dispatch_level || 0));
    const segBarHtml = sourceTickets.length > 0 ? `<div class="smgmt-seg-bar" id="smgmt-seg-${escHtml(label)}">${sourceTickets.map((t) => {
      const liveIss = liveByNum[t.number];
      const liveStatus = liveIss ? liveIss.status : null;
      const agentStatus = liveIss ? liveIss.agent_status : null;
      let blockClass = "seg-pending";
      if (liveStatus === "done")
        blockClass = "seg-done";
      else if (agentStatus === "failed" || liveStatus === "skipped")
        blockClass = "seg-failed";
      else if (liveStatus === "in-progress" || agentStatus === "running" || currentTicket && t.number === currentTicket.number)
        blockClass = "seg-running";
      return `<div class="seg-block ${blockClass}" data-issue="${t.number}"></div>`;
    }).join("")}</div>` : "";
    const ticketRowsHtml = _smgmtRunningTicketRowsHtml(label, tickets);
    const runCollapsedClass = isCollapsed ? " smgmt-collapsed" : "";
    const runCollapseLabel = (isCollapsed ? "Expand " : "Collapse ") + escHtml(sprintLabelDisplay(label));
    return `
    <div class="smgmt-sprint-card smgmt-running smgmt-running-clickable${runCollapsedClass}" id="smgmt-card-${escHtml(label)}"
         role="button" tabindex="0"
         title="Open the Running pane"
         onclick="if(!event.target.closest('button,a,input')){_smgmtShowSubView('running');}"
         onkeydown="if((event.key==='Enter'||event.key===' ')&&!event.target.closest('button,a,input')){event.preventDefault();_smgmtShowSubView('running');}">
      <div class="smgmt-running-stripe"></div>
      <div class="smgmt-sprint-header">
        <div class="smgmt-sprint-header-left">
          <button class="smgmt-collapse-btn" id="smgmt-collapse-btn-${escHtml(label)}"
                  onclick="smgmtToggleCollapse('${escHtml(label)}')"
                  aria-label="${runCollapseLabel}"
                  title="${runCollapseLabel}"
                  onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();smgmtToggleCollapse('${escHtml(label)}');}">
            <i class="ti ti-chevron-down"></i></button>
          <i class="ti ti-layout-kanban" style="font-size:14px;color:var(--green)"></i>
          <span class="smgmt-sprint-name">${escHtml(sprintLabelDisplay(label))}</span>
          <span class="smgmt-running-badge" id="smgmt-running-badge-${escHtml(label)}">
            <span class="smgmt-running-badge-dot"></span>${totalCount > 0 ? `${completeCount}/${totalCount}` : "-"}
          </span>
        </div>
        <div class="smgmt-sprint-header-right">
          <span class="smgmt-sprint-meta" id="smgmt-elapsed-${escHtml(label)}">${timeSpentSec > 0 ? `elapsed ${_fmtRunningTime(timeSpentSec)}` : ""}</span>
          <!-- Cancel sprint button removed (issue #2251) -->
        </div>
      </div>
      <div class="smgmt-outcome-band" id="smgmt-running-stats-${escHtml(label)}">
        <span class="oc-done" id="smgmt-rs-done-${escHtml(label)}">${doneCount} DONE</span>
        <span class="oc-fail ${failedCount > 0 ? "" : "muted"}" id="smgmt-rs-failed-${escHtml(label)}">${failedCount} FAILED</span>
        <span class="oc-skip" id="smgmt-rs-skipped-${escHtml(label)}">${skippedCount} SKIPPED</span>
        <span class="oc-est" id="smgmt-rs-est-${escHtml(label)}">${estRemMins != null ? `\u21A9 ${estRemMins}m EST. REMAINING` : "\u21A9 EST. REMAINING"}</span>
        <span class="oc-spacer"></span>
        ${segBarHtml}
        <span class="smgmt-outcome-dur" id="smgmt-rs-time-${escHtml(label)}">${_fmtRunningTime(timeSpentSec)}</span>
      </div>
      <div id="smgmt-active-agents-wrap-${escHtml(label)}">${_smgmtActiveAgentsHtml(live, label)}</div>
      <div id="smgmt-levels-wrap-${escHtml(label)}">${_smgmtLevelsHtml(live, label)}</div>
      <div class="smgmt-sprint-tickets" id="smgmt-tickets-${escHtml(label)}">
        ${ticketRowsHtml || ""}
      </div>
      ${renderProgressActivity2(
      {
        status: "running",
        mode: totalCount > 0 ? "bar" : "indeterminate",
        current: currentTicket ? `#${currentTicket.number}` : "",
        done: completeCount,
        total: totalCount,
        est_remaining_minutes: estRemMins != null ? estRemMins : void 0,
        log_tail: recentLogLines
      },
      {
        id: `running-${escHtml(label)}`,
        colorize: typeof colorizeLogLine === "function" ? colorizeLogLine : null,
        logHeaderAgentHtml: `<span class="smgmt-live-log-agent" id="smgmt-live-agent-${escHtml(label)}">${_smgmtLiveAgentBadgesHtml(live)}</span>`
      }
    )}
    </div>`;
  }
  function _smgmtRollupText(items) {
    const count = items.length;
    if (count === 0)
      return "0 tickets";
    let totalMins = 0, unestimated = 0;
    for (const t of items) {
      const size = _smgmtTicketSize(t);
      const mins = size ? _sizeMinutes(size) : 0;
      if (mins > 0)
        totalMins += mins;
      else
        unestimated++;
    }
    const countStr = `${count} ticket${count !== 1 ? "s" : ""}`;
    if (unestimated === count)
      return countStr;
    const h = totalMins / 60;
    const timeStr = h < 1 ? `~${totalMins}m` : `~${parseFloat((Math.round(h * 10) / 10).toFixed(1))}h`;
    return `${countStr} \xB7 ${timeStr}`;
  }
  function _smgmtTicketSize(t) {
    if (!t)
      return null;
    const cached = Object.prototype.hasOwnProperty.call(_estDataCache, t.number) ? _estDataCache[t.number] : void 0;
    let size = cached && cached.size ? cached.size : t.size || null;
    if (!size && t.labels) {
      for (const lbl of t.labels) {
        const m = /^size-([SMLX]+)$/.exec(lbl.name || "");
        if (m) {
          size = m[1];
          break;
        }
      }
    }
    return size || null;
  }
  function _smgmtTicketHasEstimate(t) {
    return _smgmtTicketSize(t) !== null;
  }
  function _smgmtCardStatusSentence(label, opts) {
    const {
      isRunning,
      isLinger,
      isHasRework,
      isReadyToMerge,
      isAwaitingMerge,
      planState,
      outcome,
      tickets,
      parent,
      isPostRun,
      isRunningView
    } = opts;
    if (isRunning)
      return "";
    if (isHasRework) {
      const c = outcome && outcome.counts || {};
      const done = c.done || 0;
      const failed = c.failed || 0;
      const total = outcome && Array.isArray(outcome.issues) ? outcome.issues.length : 0;
      if (total > 0 && failed > 0) {
        return `${done} of ${total} passed, ${failed} need${failed === 1 ? "s" : ""} rework. Re-run or merge what passed.`;
      }
      return "Some tickets need rework. Re-run or merge what passed.";
    }
    if (isLinger)
      return "Sprint finished. Snapshot kept 1 hour.";
    if (isReadyToMerge || isAwaitingMerge) {
      return "All tickets passed. Ready to merge.";
    }
    if (!isPostRun && !isRunningView) {
      const n = tickets.length;
      const parentShort = parent ? sprintLabelDisplay(parent).replace("Sprint ", "") : "";
      const held = n > 0 && parentShort ? ` Holds the ${n} ticket${n !== 1 ? "s" : ""} carried from ${parentShort}.` : n > 0 ? ` Holds ${n} ticket${n !== 1 ? "s" : ""}.` : "";
      if (_smgmtAnySprintRunning) {
        const blocker = typeof _smgmtRunningBlockerShort === "function" ? _smgmtRunningBlockerShort() : "another sprint";
        return `Ready to run.${held} Waiting on ${blocker} to finish.`;
      }
      if (!planState || planState === "draft" || planState === "planning") {
        return tickets.length === 0 ? "No tickets yet. Drag some from the backlog." : _smgmtGoalRequired() ? "Set a sprint goal to enable the run." : "Ready to run.";
      }
      return held ? `Ready to run.${held}` : "Ready to run.";
    }
    if (_smgmtAnySprintRunning) {
      return "Blocked: another sprint is running.";
    }
    return tickets.length === 0 ? "No tickets. Add some from the backlog." : "Ready to run.";
  }
  function _smgmtRunningBlockerShort() {
    if (!_smgmtRunningLabels || _smgmtRunningLabels.size === 0)
      return "";
    const lbl = [..._smgmtRunningLabels][0];
    const m = String(lbl).match(/sprint-(\d+(?:\.\d+)?)/);
    return m ? `S${m[1]}` : sprintLabelDisplay(lbl);
  }
  function _smgmtTicketEstHtml(ticket) {
    const activity = typeof globalThis !== "undefined" && globalThis._smgmtRowActivity ? globalThis._smgmtRowActivity[ticket.number] : null;
    if (activity) {
      const label = activity === "fixing-ac" ? "fixing AC\u2026" : "estimating\u2026";
      return `<span class="smgmt-ticket-est smgmt-ticket-est--pending" id="smgmt-ticket-est-${ticket.number}" aria-label="${label}"><span class="smgmt-estimating-dot" aria-hidden="true"></span></span>`;
    }
    const size = _smgmtTicketSize(ticket);
    if (!size) {
      return `<span class="smgmt-ticket-est" id="smgmt-ticket-est-${ticket.number}"></span>`;
    }
    const mins = _sizeMinutes(size);
    return `<span class="smgmt-ticket-est" id="smgmt-ticket-est-${ticket.number}">${mins}m</span>`;
  }
  function _smgmtUpdateColRollup(label, items) {
    const el = document.getElementById(`smgmt-col-rollup-${label}`);
    if (el)
      el.textContent = _smgmtRollupText(items);
  }
  function _smgmtTicketRowHtml(ticket, label, elapsedSecs = null) {
    const hasRework = (ticket.labels || []).some(
      (l) => l.name === "need-rework" || l.name === "needs-rework"
    );
    const statusClass = hasRework ? "smgmt-status-need-rework" : {
      backlog: "smgmt-status-backlog",
      "in-progress": "smgmt-status-in-progress",
      sit: "smgmt-status-sit",
      uat: "smgmt-status-uat",
      done: "smgmt-status-done"
    }[ticket.status] || "smgmt-status-backlog";
    const statusLabel = hasRework ? "needs rework" : ticket.status || "backlog";
    const _outcomeMap = {
      done: ["ti-circle-check", "outcome-success"],
      uat: ["ti-circle-check", "outcome-success"],
      "needs-rework": ["ti-circle-x", "outcome-rework"],
      "in-progress": ["ti-circle-dot", "outcome-active"],
      sit: ["ti-circle-dot", "outcome-active"]
    };
    const _oc = hasRework ? ["ti-circle-x", "outcome-rework"] : _outcomeMap[ticket.status] || ["ti-circle", "outcome-backlog"];
    const outcomeIconHtml = `<i class="ti ${_oc[0]} smgmt-outcome-icon ${_oc[1]}" title="${escHtml(statusLabel)}"></i>`;
    const sizeValue = _smgmtTicketSize(ticket) || "";
    const hasEstimate = sizeValue !== "";
    const sizeAttr = sizeValue ? ` data-size="${escHtml(sizeValue)}"` : "";
    const estimateBadgeHtml = _smgmtEstimateBadgeHtml(ticket.number);
    const _cachedEst = Object.prototype.hasOwnProperty.call(
      _estDataCache,
      ticket.number
    ) ? _estDataCache[ticket.number] : void 0;
    const sizePillHtml = sizeValue && !(_cachedEst && _cachedEst.size) ? `<span class="smgmt-ticket-size-pill" title="\u2248${_sizeMinutes(sizeValue)} min">${escHtml(sizeValue)}</span>` : "";
    const staleBadgeHtml = ticket.estimate_stale && hasEstimate ? `<button class="smgmt-stale-badge" data-stale="true" tabindex="0"
         title="Estimate may be outdated. Issue body changed since last estimate"
         onclick="event.stopPropagation();_smgmtReEstimate(${ticket.number},this)"
         onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();event.stopPropagation();_smgmtReEstimate(${ticket.number},this);}">stale</button>` : "";
    const reEstBtnHtml = _smgmtEstimatorAvailable && !ticket.estimate_stale ? `<button class="smgmt-reestimate-btn" tabindex="0" title="Re-estimate this ticket"
         onclick="event.stopPropagation();_smgmtReEstimate(${ticket.number},this)"
         onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();event.stopPropagation();_smgmtReEstimate(${ticket.number},this);}">Re-estimate</button>` : "";
    const riskFlagIconsHtml = _smgmtRiskFlagIconsHtml(ticket.number);
    const schedDepHtml = _smgmtSchedDepHtml(ticket);
    const _planningAgent = ticket.status === "in-progress" ? "coder" : ticket.status === "sit" ? "tester" : null;
    const planningAgentHtml = _planningAgent ? `<span class="smgmt-ticket-agent-tag ${_smgmtAgentTagClass(_planningAgent)}">${escHtml(_planningAgent.toUpperCase())}</span>` : "";
    const ticketLabelNames = (ticket.labels || []).map((l) => l.name).join(",");
    const sk = escHtml(label);
    return `
    <div class="smgmt-ticket" id="smgmt-ticket-${ticket.number}"
         tabindex="-1"
         data-issue="${ticket.number}"
         data-sprint="${sk}"${sizeAttr}
         data-labels="${escHtml(ticketLabelNames)}"
         oncontextmenu="_smgmtCtxMenuOpen(event,${ticket.number})">
      ${outcomeIconHtml}
      <a class="smgmt-ticket-num" href="${escHtml(ticket.url || "#")}" target="_blank"
         rel="noopener" draggable="false" onclick="event.stopPropagation()">#${ticket.number}</a>
      <span class="smgmt-ticket-title" title="${escHtml(ticket.title)}">${escHtml(ticket.title)}</span>
      ${sizePillHtml}${staleBadgeHtml}${estimateBadgeHtml}${riskFlagIconsHtml}${schedDepHtml}${reEstBtnHtml}
      ${hasRework ? '<span class="smgmt-lbl-rejected">TESTER REJECTED</span>' : ""}
      ${elapsedSecs != null ? `<span class="smgmt-ticket-elapsed" title="Actual time spent">${Math.round(elapsedSecs / 60)}m</span>` : ""}
      ${_smgmtTicketEstHtml(ticket)}
      ${planningAgentHtml}
      <span class="smgmt-ticket-status ${statusClass}">${escHtml(statusLabel)}</span>
      <button class="btn-view-log" tabindex="0" title="View issue log" aria-label="View issue log"
              onclick="event.stopPropagation();openLvIssueLog(${ticket.number},'${sk}',_smgmtRepo()||'')">
        <i class="ti ti-file-text"></i></button>
      <button class="smgmt-row-menu-btn" tabindex="0" title="Ticket actions" aria-label="Ticket actions" aria-haspopup="true" aria-expanded="false"
              onclick="event.stopPropagation();_smgmtRowMenuOpen(event, ${ticket.number}, '${sk}', ${hasEstimate})"
              onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();event.stopPropagation();_smgmtRowMenuOpen(event,${ticket.number},'${sk}',${hasEstimate});}">
        <i class="ti ti-menu-2"></i></button>
      <button class="t-details-btn" onclick="event.stopPropagation();toggleTicketRow('${sk}',${ticket.number})">
        <span class="t-dbtn-label">Details</span> <span id="caret-${sk}-${ticket.number}">\u25BC</span>
      </button>
    </div>
    <div class="ticket-expand" id="ex-${sk}-${ticket.number}" style="display:none">
      <div class="ex-row">
        <span class="ex-label">Conflicts</span>
        <span class="ex-conflicts-val">-</span>
      </div>
      <div class="ex-row">
        <span class="ex-label">Execution</span>
        <span class="ex-exec-val">-</span>
      </div>
      <div class="ex-actions">
        <button class="ex-btn" onclick="event.stopPropagation();_smgmtReEstimate(${ticket.number},this)"><i class="ti ti-sparkles" style="font-size:12px"></i> Re-estimate</button>
        <button class="ex-btn" onclick="event.stopPropagation();_smgmtRowMenuOpen(event,${ticket.number},'${sk}',${hasEstimate})"><i class="ti ti-arrow-right" style="font-size:12px"></i> Move to sprint</button>
        <button class="ex-btn ex-btn-danger" onclick="event.stopPropagation();_smgmtCloseIssueOpen(${ticket.number})"><i class="ti ti-x" style="font-size:12px"></i> Close ticket</button>
      </div>
    </div>`;
  }
  function _smgmtRenderBacklog(tickets) {
    _blBacklogAll = tickets || [];
    const countEl = document.getElementById("smgmt-backlog-count");
    const ticketsEl = document.getElementById("smgmt-backlog-tickets");
    if (!ticketsEl)
      return;
    const filtered = _blApplyFilters(_blBacklogAll);
    if (countEl) {
      const total = _blBacklogAll.length, shown = filtered.length;
      countEl.textContent = total > 0 ? `${shown === total ? total : `${shown} of ${total}`} ticket${total !== 1 ? "s" : ""}` : "0 tickets";
    }
    const backlogBulkBtn = document.getElementById("smgmt-backlog-bulk-est-btn");
    if (backlogBulkBtn) {
      const hasUnsized = _blBacklogAll.some((t) => !_smgmtTicketHasEstimate(t));
      backlogBulkBtn.classList.toggle("hidden", !hasUnsized);
    }
    const sorted = [...filtered].sort((a, b) => b.number - a.number);
    const allSprintNums = (_smgmtData?.sprints || []).sort((a, b) => a - b);
    const hasActiveSelection = typeof _smgmtSelectedIssues !== "undefined" && _smgmtSelectedIssues.size > 0;
    if (!hasActiveSelection) {
      if (sorted.length === 0) {
        const msg = _blBacklogAll.length === 0 ? "No backlog tickets. All caught up" : "No tickets match the active filters";
        ticketsEl.innerHTML = `<div style="padding:var(--space-3) var(--space-4);text-align:center;color:var(--text-sub);font-size:12px;">${msg}</div>`;
      } else {
        ticketsEl.innerHTML = sorted.map((t) => _smgmtBacklogTicketHtml(t, allSprintNums)).join("");
      }
    }
    _blSyncFilterPills();
    if (typeof _smgmtUpdateSelectionUI === "function") {
      _smgmtUpdateSelectionUI();
    } else {
      _blUpdateActions();
    }
  }
  var _BACKLOG_CHIP_LIMIT = 3;
  var _BACKLOG_CHIP_KEEP_RE = /^(uat|sit|in-progress|needs-rework|blocked|sprint-.+)$/i;
  function _smgmtBacklogLabelChipsHtml(labels) {
    if (!labels || !labels.length)
      return "";
    const kept = labels.map((l) => typeof l === "string" ? l : l.name || "").filter((n) => _BACKLOG_CHIP_KEEP_RE.test(n));
    if (!kept.length)
      return "";
    const visible = kept.slice(0, _BACKLOG_CHIP_LIMIT);
    const overflow = kept.length - visible.length;
    const chips = visible.map((name) => {
      const lc = name.toLowerCase();
      let mod = "";
      if (lc === "uat")
        mod = "smgmt-bl-label-chip--uat";
      else if (lc === "sit" || lc === "in-progress")
        mod = "smgmt-bl-label-chip--active";
      else if (lc === "needs-rework" || lc === "blocked")
        mod = "smgmt-bl-label-chip--alert";
      const cls = mod ? `smgmt-bl-label-chip ${mod}` : "smgmt-bl-label-chip";
      return `<span class="${cls}">${escHtml(name)}</span>`;
    });
    if (overflow > 0) {
      chips.push(`<span class="smgmt-bl-label-chip smgmt-bl-label-chip--overflow">+${overflow}</span>`);
    }
    return `<span class="smgmt-bl-label-chips">${chips.join("")}</span>`;
  }
  function _smgmtBacklogTicketHtml(ticket, _sprintNums) {
    const hasEstimate = _smgmtTicketHasEstimate(ticket);
    const backlogLabelNames = (ticket.labels || []).map((l) => l.name).join(",");
    const schedDepHtml = _smgmtSchedDepHtml(ticket);
    const sizeValue = _smgmtTicketSize(ticket) || "";
    const sizeAttr = sizeValue ? ` data-size="${escHtml(sizeValue)}"` : "";
    const sizePillHtml = sizeValue ? `<span class="smgmt-ticket-size-pill">${escHtml(sizeValue)}</span>` : "";
    const estHtml = _smgmtTicketEstHtml(ticket);
    const labelChipsHtml = _smgmtBacklogLabelChipsHtml(ticket.labels);
    const draftLabel = _smgmtOrderedLabels ? _smgmtOrderedLabels.find((l) => {
      if (_smgmtResolvedAncestors.has(l) || _smgmtRunningLabels.has(l))
        return false;
      const ps = ((_smgmtData?.sprint_plan_states || {})[l] || "").toLowerCase();
      return ["draft", "planned", "planning"].includes(ps);
    }) : null;
    const addToSprintBtn = draftLabel ? `<button class="smgmt-add-to-sprint-btn" tabindex="0"
         title="Add to ${escHtml(sprintLabelDisplay(draftLabel))}"
         onclick="event.stopPropagation();smgmtAddToDraft(${ticket.number},'${escHtml(draftLabel)}')">
         <i class="ti ti-circle-plus"></i> Add to ${escHtml(sprintLabelDisplay(draftLabel).replace("Sprint ", "S"))}</button>` : "";
    const isSelected = typeof _smgmtSelectedIssues !== "undefined" && _smgmtSelectedIssues.has(ticket.number);
    return `
    <div class="smgmt-ticket bl-row bl-row--selectable${isSelected ? " is-selected" : ""}" id="smgmt-ticket-${ticket.number}"
         data-issue="${ticket.number}"
         data-sprint=""${sizeAttr}
         data-labels="${escHtml(backlogLabelNames)}"
         onclick="_smgmtRowClickSelect(event,${ticket.number})"
         oncontextmenu="_smgmtCtxMenuOpen(event,${ticket.number})">
      <input type="checkbox" class="smgmt-ticket-cb" ${isSelected ? "checked" : ""}
             title="Select for bulk add to a sprint"
             onclick="event.stopPropagation()"
             onchange="_smgmtToggleSelect(${ticket.number}, this.checked)">
      <a class="smgmt-ticket-num" href="${escHtml(ticket.url || "#")}" target="_blank"
         rel="noopener" onclick="event.stopPropagation()">#${ticket.number}</a>
      <span class="smgmt-ticket-title" title="${escHtml(ticket.title)}">${escHtml(ticket.title)}</span>
      ${schedDepHtml}${sizePillHtml}${estHtml}${labelChipsHtml}
      ${addToSprintBtn}
      <button class="smgmt-row-menu-btn" tabindex="0" title="Ticket actions" aria-label="Ticket actions" aria-haspopup="true" aria-expanded="false"
              onclick="event.stopPropagation();_smgmtRowMenuOpen(event, ${ticket.number}, null, ${hasEstimate})"
              onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();event.stopPropagation();_smgmtRowMenuOpen(event,${ticket.number},null,${hasEstimate});}">
        <i class="ti ti-menu-2"></i></button>
    </div>`;
  }
  function _smgmtAncestorMergeState(label, outcome) {
    if (!outcome)
      return "unknown";
    const counts = outcome.counts || {};
    const done = counts.done || 0;
    if (done === 0)
      return "failed";
    const meta = typeof _smgmtStateMeta === "function" ? _smgmtStateMeta(outcome, (outcome.issues || []).length) : { state: "unknown" };
    const state = meta.state;
    if (state === "ready_to_merge" || state === "partial_finished")
      return "needs_merge";
    if (state === "needs_rework")
      return "needs_merge";
    if (state === "completed")
      return "merged";
    if (_smgmtFinishedLabels && _smgmtFinishedLabels.has(label) && done > 0)
      return "merged";
    return "needs_merge";
  }
  function _smgmtAncestorStatsLine(outcome) {
    if (!outcome)
      return "";
    const c = outcome.counts || {};
    const parts = [];
    if (c.done)
      parts.push(`${c.done} done`);
    if (c.failed)
      parts.push(`${c.failed} failed`);
    if (c.uat)
      parts.push(`${c.uat} awaiting UAT`);
    if (c.skipped)
      parts.push(`${c.skipped} incomplete`);
    if (outcome.wall_clock_secs) {
      parts.push(`${_fmtRunningTime(outcome.wall_clock_secs)} elapsed`);
    }
    return parts.join(" \xB7 ");
  }
  function _smgmtAncestorCarrySummary(outcome, childLabel, mergeState) {
    if (!outcome)
      return "";
    const counts = outcome.counts || {};
    const done = counts.done || 0;
    const carried = (counts.failed || 0) + (counts.skipped || 0);
    const uat = counts.uat || 0;
    const childDisplay = childLabel ? sprintLabelDisplay(childLabel).replace("Sprint ", "") : "";
    if (mergeState === "failed") {
      if (carried > 0 && childDisplay) {
        return `${done} merged \xB7 ${carried} carried \u2192 ${childDisplay}`;
      }
      if (carried > 0)
        return `${done} merged \xB7 ${carried} carried`;
      return `${done} merged`;
    }
    if (mergeState === "needs_merge") {
      let summary2 = `${done} passed`;
      if (uat > 0)
        summary2 += ` \xB7 ${uat} awaiting UAT`;
      if (carried > 0 && childDisplay)
        summary2 += ` \xB7 ${carried} reworked \u2192 ${childDisplay}`;
      else if (carried > 0)
        summary2 += ` \xB7 ${carried} reworked`;
      return `${summary2} \xB7 not merged yet`;
    }
    let summary = `${done} merged`;
    if (uat > 0)
      summary += ` \xB7 ${uat} awaiting UAT`;
    if (carried > 0 && childDisplay)
      summary += ` \xB7 ${carried} reworked \u2192 ${childDisplay}`;
    else if (carried > 0)
      summary += ` \xB7 ${carried} reworked`;
    return summary;
  }
  function _smgmtAncestorTicketsHtml(label, outcome, childLabel) {
    const issues = outcome && outcome.issues || [];
    if (issues.length === 0) {
      return '<div class="slp-no-tickets">No ticket data available.</div>';
    }
    const repo = _smgmtRepo();
    const childDisplay = childLabel ? sprintLabelDisplay(childLabel).replace("Sprint ", "") : "";
    return issues.map((iss) => {
      const o = iss.outcome || "skipped";
      const issueUrl = repo ? `https://github.com/${repo}/issues/${iss.number}` : "#";
      const elapsed = iss.elapsed_secs != null && iss.elapsed_secs > 0 ? `<span class="slp-ticket-elapsed">${escHtml(_fmtRunningTime(iss.elapsed_secs))}</span>` : "";
      if (o === "done") {
        return `<div class="slp-ancestor-ticket-row">
          <span class="slp-ticket-merged" title="Done"><i class="ti ti-circle-check"></i></span>
          <a class="smgmt-ticket-num" href="${escHtml(issueUrl)}" target="_blank" rel="noopener"
             onclick="event.stopPropagation()">#${iss.number}</a>
          <span class="smgmt-ticket-title slp-ticket-title" title="${escHtml(iss.title)}">${escHtml(iss.title)}</span>
          <span class="slp-fate-merged">done</span>${elapsed}
        </div>`;
      }
      if (o === "uat") {
        return `<div class="slp-ancestor-ticket-row">
          <span class="slp-ticket-uat" title="Awaiting UAT sign-off"><i class="ti ti-hourglass"></i></span>
          <a class="smgmt-ticket-num" href="${escHtml(issueUrl)}" target="_blank" rel="noopener"
             onclick="event.stopPropagation()">#${iss.number}</a>
          <span class="smgmt-ticket-title slp-ticket-title" title="${escHtml(iss.title)}">${escHtml(iss.title)}</span>
          <span class="slp-fate-uat">awaiting UAT</span>${elapsed}
        </div>`;
      }
      if (o === "failed") {
        return `<div class="slp-ancestor-ticket-row">
          <span class="slp-ticket-failed" title="Failed / rework"><i class="ti ti-circle-x"></i></span>
          <a class="smgmt-ticket-num" href="${escHtml(issueUrl)}" target="_blank" rel="noopener"
             onclick="event.stopPropagation()">#${iss.number}</a>
          <span class="smgmt-ticket-title slp-ticket-title" title="${escHtml(iss.title)}">${escHtml(iss.title)}</span>
          <span class="slp-fate-failed">failed</span>${elapsed}
        </div>`;
      }
      if (childDisplay) {
        return `<div class="slp-ancestor-ticket-row">
          <span class="slp-ticket-carried" title="Carried to ${escHtml(childDisplay)}"><i class="ti ti-arrow-right"></i></span>
          <a class="smgmt-ticket-num" href="${escHtml(issueUrl)}" target="_blank" rel="noopener"
             onclick="event.stopPropagation()">#${iss.number}</a>
          <span class="smgmt-ticket-title slp-ticket-title" title="${escHtml(iss.title)}">${escHtml(iss.title)}</span>
          <span class="slp-fate-carried">carried \u2192 ${escHtml(childDisplay)}</span>${elapsed}
        </div>`;
      }
      return `<div class="slp-ancestor-ticket-row">
          <span class="slp-ticket-incomplete" title="Incomplete"><i class="ti ti-dots"></i></span>
          <a class="smgmt-ticket-num" href="${escHtml(issueUrl)}" target="_blank" rel="noopener"
             onclick="event.stopPropagation()">#${iss.number}</a>
          <span class="smgmt-ticket-title slp-ticket-title" title="${escHtml(iss.title)}">${escHtml(iss.title)}</span>
          <span class="slp-fate-incomplete">incomplete</span>${elapsed}
        </div>`;
    }).join("");
  }
  function _smgmtAncestorRowHtml(label, outcome, childLabel) {
    const mergeState = _smgmtAncestorMergeState(label, outcome || null);
    const safeLabel = escHtml(label);
    const rerunInto = childLabel || (_smgmtData?.sprint_rerun_into || {})[label];
    let statusIcon, statusText, statusCls;
    if (mergeState === "merged") {
      statusIcon = "ti-circle-check";
      statusText = "Merged";
      statusCls = "slp-merged";
    } else if (mergeState === "needs_merge") {
      statusIcon = "ti-alert-triangle";
      statusText = "Needs merge";
      statusCls = "slp-needs-merge";
    } else if (mergeState === "failed") {
      statusIcon = "ti-circle-x";
      statusText = "Failed";
      statusCls = "slp-failed";
    } else {
      statusIcon = "ti-clock";
      statusText = "Pending";
      statusCls = "slp-pending";
    }
    const carrySummary = _smgmtAncestorCarrySummary(
      outcome || null,
      rerunInto,
      mergeState
    );
    const durationHtml = outcome && outcome.wall_clock_secs != null && outcome.wall_clock_secs > 0 ? `<span class="slp-ancestor-duration">${escHtml(_fmtRunningTime(outcome.wall_clock_secs))}</span>` : "";
    let ticketsHtml;
    if (outcome === void 0) {
      ticketsHtml = '<div class="slp-no-tickets">Loading outcome data\u2026</div>';
    } else if (!outcome) {
      ticketsHtml = '<div class="slp-no-tickets">No run data for this sprint. Tickets may have moved to a child sprint.</div>';
    } else {
      const statsLine = _smgmtAncestorStatsLine(outcome);
      const statsHtml = statsLine ? `<div class="slp-ancestor-stats">${escHtml(statsLine)}</div>` : "";
      const listHtml2 = (outcome.issues || []).length > 0 ? _smgmtAncestorTicketsHtml(label, outcome, rerunInto) : '<div class="slp-no-tickets">No per-ticket records found.</div>';
      ticketsHtml = statsHtml + listHtml2;
    }
    const actionsHtml = mergeState === "needs_merge" ? `<div class="slp-ancestor-actions">
          <button class="smgmt-finish-btn sc-merge-link"
                  onclick="event.stopPropagation();smgmtFinishSprint('${safeLabel}')">
            <i class="ti ti-flag-check"></i> Merge Sprint</button>
        </div>` : "";
    return `<div class="slp-ancestor-row" id="smgmt-card-${safeLabel}"
               onclick="smgmtToggleAncestor('${safeLabel}')">
    <div class="slp-ancestor-header">
      <button class="smgmt-collapse-btn slp-ancestor-toggle"
              aria-label="Expand ${escHtml(sprintLabelDisplay(label))}"
              title="Expand ${escHtml(sprintLabelDisplay(label))}"
              onclick="event.stopPropagation();smgmtToggleAncestor('${safeLabel}')">
        <i class="ti ti-chevron-right"></i>
      </button>
      <span class="slp-merge-mark ${statusCls}">
        <i class="ti ${statusIcon}"></i>
        <span class="slp-mark-text">${escHtml(statusText)}</span>
      </span>
      <span class="slp-ancestor-name">${escHtml(sprintLabelDisplay(label))}</span>
      ${carrySummary ? `<span class="slp-carry-summary">${escHtml(carrySummary)}</span>` : ""}
      ${durationHtml}
      <button class="slp-ancestor-menu" type="button"
              title="Sprint actions"
              aria-label="Sprint actions"
              onclick="event.stopPropagation();smgmtToggleAncestor('${safeLabel}')">
        <i class="ti ti-menu-2"></i>
      </button>
    </div>
    <div class="slp-ancestor-body" id="slp-body-${safeLabel}" hidden>
      <div class="slp-ancestor-tickets" id="slp-tickets-${safeLabel}">
        ${ticketsHtml}
      </div>
      ${actionsHtml}
    </div>
  </div>`;
  }
  function smgmtToggleAncestor(label) {
    const body = document.getElementById(`slp-body-${label}`);
    const toggleIcon = document.querySelector(
      `#smgmt-card-${CSS.escape(label)} .slp-ancestor-toggle i`
    );
    if (!body)
      return;
    const isExpanded = !body.hidden;
    body.hidden = isExpanded;
    if (toggleIcon) {
      toggleIcon.className = isExpanded ? "ti ti-chevron-right" : "ti ti-chevron-down";
    }
    try {
      localStorage.setItem(`slp_ancestor_${label}`, isExpanded ? "0" : "1");
    } catch (_) {
    }
  }
  var _lastGuideArgs = null;
  function _smgmtFocusGuideHtml(data, orderedLabels, bySprint) {
    const steps = [];
    const planStates = data.sprint_plan_states || {};
    const rerunInto = data.sprint_rerun_into || {};
    const finishedSet = new Set(data.finished_sprints || []);
    const lineageLabels = (orderedLabels || []).filter(
      (l) => _smgmtResolvedAncestors.has(l)
    );
    for (const label of lineageLabels) {
      const outcome = _smgmtOutcomeCache[label] || null;
      const mergeState = _smgmtAncestorMergeState(label, outcome);
      const display = sprintLabelDisplay(label);
      if (mergeState === "needs_merge") {
        const c = outcome && outcome.counts || {};
        const done = c.done || 0;
        const carried = (c.failed || 0) + (c.skipped || 0);
        steps.push({
          text: `${escHtml(display)} needs a merge decision: ${done} merged, ${carried} reworked`,
          priority: "high"
        });
      }
    }
    for (const label of data._signoffWaiting || []) {
      const display = sprintLabelDisplay(label);
      const href = `?view=history&sprint=${encodeURIComponent(label)}`;
      steps.push({
        text: `Sign off ${escHtml(display)} \xB7 <a href="${href}">Open UAT</a>`,
        priority: "high"
      });
    }
    const draftLabel = (orderedLabels || []).find((l) => {
      if (_smgmtResolvedAncestors.has(l) || _smgmtRunningLabels.has(l))
        return false;
      if (finishedSet.has(l) || (bySprint[l] || []).length === 0)
        return false;
      const ps = (planStates[l] || "").toLowerCase();
      return ["draft", "planned", "planning"].includes(ps) || _smgmtCardBucket(l, planStates) === "draft";
    });
    const upNextCandidates = (orderedLabels || []).filter((l) => {
      if (_smgmtResolvedAncestors.has(l))
        return false;
      if (_smgmtRunningLabels.has(l))
        return false;
      if (_smgmtCardBucket(l, planStates) === "running")
        return false;
      if (l === draftLabel)
        return false;
      if (finishedSet.has(l))
        return false;
      return (bySprint[l] || []).length > 0;
    });
    if (upNextCandidates.length > 0) {
      const nextLabel = upNextCandidates[0];
      const nextDisplay = sprintLabelDisplay(nextLabel);
      const nextRd = planGetReadiness(nextLabel);
      const blocker = _smgmtAnySprintRunning && typeof _smgmtRunningBlockerShort === "function" ? _smgmtRunningBlockerShort() : "";
      const sentence = planReadinessSentence(nextDisplay, nextRd);
      steps.push({
        text: blocker && nextRd && nextRd.ready ? `${escHtml(sentence)}, blocked: ${escHtml(blocker)} running` : escHtml(sentence),
        priority: "med"
      });
    }
    if (draftLabel) {
      const draftDisplay = sprintLabelDisplay(draftLabel);
      const draftTickets = bySprint[draftLabel] || [];
      let usedMin = 0;
      for (const t of draftTickets) {
        usedMin += _sizeMinutes(_smgmtTicketSize(t)) || 0;
      }
      const headroomH = Math.max(0, Math.round((180 - usedMin) / 60));
      const goalNote = "needs a goal";
      const draftRd = planGetReadiness(draftLabel);
      steps.push({
        text: draftRd && !draftRd.ready ? escHtml(planReadinessSentence(draftDisplay, draftRd)) : `Finish planning ${escHtml(draftDisplay)}: ${goalNote} \xB7 ${headroomH}h headroom left`,
        priority: "low"
      });
    }
    const resolved = [];
    for (const label of lineageLabels) {
      const outcome = _smgmtOutcomeCache[label] || null;
      const mergeState = _smgmtAncestorMergeState(label, outcome);
      if (mergeState !== "merged" && mergeState !== "failed")
        continue;
      const display = sprintLabelDisplay(label).replace("Sprint ", "");
      const child = rerunInto[label];
      const childShort = child ? sprintLabelDisplay(child).replace("Sprint ", "") : "";
      let text = `${escHtml(display)} merged`;
      if (mergeState === "failed" && childShort) {
        const carried = (outcome && outcome.counts || {}).failed || 0;
        text = `${escHtml(display)} merged \xB7 ${escHtml(childShort)} failed (${carried} carried into ${escHtml(childShort)})`;
      }
      resolved.push({ text: `${text}: resolved`, resolved: true });
    }
    if (steps.length === 0 && resolved.length === 0)
      return "";
    const allSteps = [
      ...steps.map((s, i) => ({ ...s, num: i + 1 })),
      ...resolved.map((s) => ({ ...s, num: null }))
    ];
    const stepHtml = allSteps.map((s) => {
      if (s.resolved) {
        return `<div class="smgmt-focus-step smgmt-focus-step--resolved"><span class="smgmt-focus-check" aria-hidden="true"><i class="ti ti-check"></i></span><span class="smgmt-focus-text">${s.text}</span></div>`;
      }
      return `<div class="smgmt-focus-step"><span class="smgmt-focus-num smgmt-focus-num--${s.priority}">${s.num}</span><span class="smgmt-focus-text">${s.text}</span></div>`;
    }).join("");
    return `<div class="smgmt-focus-guide-title">What to do, in order</div>` + stepHtml;
  }
  function _smgmtTicketsEstBreakdown(tickets) {
    const sizeCounts = { S: 0, M: 0, L: 0, XL: 0 };
    let totalMin = 0;
    for (const t of tickets || []) {
      const sz = _smgmtTicketSize(t);
      if (sz && sizeCounts[sz] !== void 0)
        sizeCounts[sz]++;
      totalMin += _sizeMinutes(sz) || 0;
    }
    return { totalMin, sizeCounts };
  }
  function _smgmtFmtBudgetHours(minutes) {
    if (minutes >= 60) {
      const h = minutes / 60;
      return Number.isInteger(h) ? `${h}h` : `${Math.round(h * 10) / 10}h`;
    }
    return `${minutes}m`;
  }
  function smgmtAddToDraft(issueNum, draftLabel) {
    if (!draftLabel)
      return;
    const fakeEvt = {
      currentTarget: document.getElementById(`smgmt-ticket-${issueNum}`) || document.body,
      stopPropagation() {
      },
      preventDefault() {
      }
    };
    if (typeof _smgmtRowMenuOpen === "function") {
      _smgmtRowMenuOpen(fakeEvt, issueNum, null, false);
    }
  }
  function _smgmtUpdateAncestorRow(label, outcome) {
    const card = document.getElementById(`smgmt-card-${label}`);
    if (!card || !card.classList.contains("slp-ancestor-row"))
      return;
    const childLabel = (_smgmtData?.sprint_rerun_into || {})[label];
    const newHtml = _smgmtAncestorRowHtml(label, outcome, childLabel);
    const wasExpanded = document.getElementById(`slp-body-${label}`)?.hidden === false;
    const tmp = document.createElement("div");
    tmp.innerHTML = newHtml;
    const newCard = tmp.firstElementChild;
    if (newCard) {
      card.replaceWith(newCard);
      if (wasExpanded) {
        const newBody = document.getElementById(`slp-body-${label}`);
        if (newBody)
          newBody.hidden = false;
        const newIcon = document.querySelector(
          `#smgmt-card-${CSS.escape(label)} .slp-ancestor-toggle i`
        );
        if (newIcon)
          newIcon.className = "ti ti-chevron-down";
      }
    }
  }
  var _boardSseTimer = null;
  var _boardSsePending = false;
  function _boardSseFireRefetch() {
    _boardSseTimer = null;
    loadSprintMgmt2(true);
  }
  function _boardSseOnInvalidated(_project) {
    if (typeof document !== "undefined" && document.hidden) {
      _boardSsePending = true;
      return;
    }
    if (_boardSseTimer !== null)
      clearTimeout(_boardSseTimer);
    _boardSseTimer = setTimeout(_boardSseFireRefetch, 2e3);
  }
  function _boardSseOnVisible() {
    if (!_boardSsePending)
      return;
    _boardSsePending = false;
    if (_boardSseTimer !== null)
      clearTimeout(_boardSseTimer);
    _boardSseTimer = setTimeout(_boardSseFireRefetch, 2e3);
  }

  // apps/dashboard/static/src/sprint-board/index.js
  globalThis._fsOpen = _fsOpen;
  globalThis._fsClose = _fsClose;
  globalThis._fsCatClass = _fsCatClass;
  globalThis._fsSelectAll = _fsSelectAll;
  globalThis.smgmtFinishSprint = smgmtFinishSprint;
  globalThis._fsConfirm = _fsConfirm;
  globalThis._fsRetry = _fsRetry;
  globalThis.finishSprintAndWait = finishSprintAndWait2;
  globalThis._bcOpen = _bcOpen;
  globalThis._bcClose = _bcClose;
  globalThis._bcCatClass = _bcCatClass;
  globalThis._bcSelectAll = _bcSelectAll;
  globalThis.smgmtBulkCompleteSprint = smgmtBulkCompleteSprint;
  globalThis._bcConfirm = _bcConfirm;
  globalThis.bulkCompleteLineageAndWait = bulkCompleteLineageAndWait2;
  globalThis.smgmtReconcileSprint = smgmtReconcileSprint;
  globalThis._recApply = _recApply;
  globalThis._recClose = _recClose;
  globalThis.smgmtOpenPreflightWarnings = smgmtOpenPreflightWarnings;
  globalThis.smgmtRunBlockedToast = smgmtRunBlockedToast;
  globalThis.smgmtRunSprint = smgmtRunSprint;
  globalThis.smgmtOpenRunOvernight = smgmtOpenRunOvernight;
  globalThis.smgmtOpenDispatchSheet = smgmtOpenDispatchSheet;
  globalThis.smgmtApproveSprint = smgmtApproveSprint;
  globalThis.smgmtRejectSprint = smgmtRejectSprint;
  globalThis._pfOpen = _pfOpen;
  globalThis._pfReset = _pfReset;
  globalThis._pfClose = _pfClose;
  globalThis._pfFetch = _pfFetch;
  globalThis._pfShowSuccess = _pfShowSuccess;
  globalThis._pfUpdateConfirmBtn = _pfUpdateConfirmBtn;
  globalThis._pfBuildWarningsHtml = _pfBuildWarningsHtml;
  globalThis._pfBuildCycleHtml = _pfBuildCycleHtml;
  globalThis._pfBuildFlagsHtml = _pfBuildFlagsHtml;
  globalThis._pfFlagShowSizePicker = _pfFlagShowSizePicker;
  globalThis._pfFlagHidePicker = _pfFlagHidePicker;
  globalThis._pfFlagAction = _pfFlagAction;
  globalThis._pfFlagReestimate = _pfFlagReestimate;
  globalThis._pfFlagAutoReestimate = _pfFlagAutoReestimate;
  globalThis._pfApproveAll = _pfApproveAll;
  globalThis._pfReestimateAll = _pfReestimateAll;
  globalThis._pfBulkClose = _pfBulkClose;
  globalThis._pfBuildDAGHtml = _pfBuildDAGHtml;
  globalThis._pfDrawDAGArrows = _pfDrawDAGArrows;
  globalThis._pfToggleTicket = _pfToggleTicket;
  globalThis._pfGetSelectedTickets = _pfGetSelectedTickets;
  globalThis._pfComputeConflicts = _pfComputeConflicts;
  globalThis._pfBuildConflictsHtml = _pfBuildConflictsHtml;
  globalThis._pfBuildOrderHtml = _pfBuildOrderHtml;
  globalThis._pfUpdateSections = _pfUpdateSections;
  globalThis._pfShowError = _pfShowError;
  globalThis._pfRetry = _pfRetry;
  globalThis._pfConfirm = _pfConfirm;
  globalThis._pfStepperInit = _pfStepperInit;
  globalThis._pfStepState = _pfStepState;
  globalThis._pfStepperAnimate = _pfStepperAnimate;
  globalThis._pfStepperSummary = _pfStepperSummary;
  globalThis.smgmtKickoffRun = smgmtKickoffRun;
  globalThis.smgmtKickoffRetry = smgmtKickoffRetry;
  globalThis._smgmtBoardLock = _smgmtBoardLock2;
  globalThis._smgmtBoardUnlock = _smgmtBoardUnlock;
  globalThis._smgmtBoardProgress = _smgmtBoardProgress2;
  globalThis._smgmtBoardLog = _smgmtBoardLog2;
  globalThis._smgmtBoardFinish = _smgmtBoardFinish2;
  globalThis._smgmtBoardHalt = _smgmtBoardHalt;
  globalThis.loadSprintMgmt = loadSprintMgmt2;
  globalThis._smgmtSprintLabelSortKey = _smgmtSprintLabelSortKey;
  globalThis._smgmtRender = _smgmtRender;
  globalThis._smgmtLabelFilterRender = _smgmtLabelFilterRender;
  globalThis._smgmtLabelFilterApply = _smgmtLabelFilterApply;
  globalThis._smgmtFetchMissingOutcomes = _smgmtFetchMissingOutcomes;
  globalThis._smgmtLoadEstimates = _smgmtLoadEstimates;
  globalThis._smgmtLoadConflicts = _smgmtLoadConflicts;
  globalThis._smgmtLoadDepOrder = _smgmtLoadDepOrder;
  globalThis._smgmtLoadGoals = _smgmtLoadGoals;
  globalThis._smgmtOutcomeBandHtml = _smgmtOutcomeBandHtml;
  globalThis._smgmtOutcomeTicketListHtml = _smgmtOutcomeTicketListHtml;
  globalThis._smgmtLoadFinishCards = _smgmtLoadFinishCards;
  globalThis._smgmtRenderFinishCard = _smgmtRenderFinishCard;
  globalThis._smgmtFinishCardInnerHtml = _smgmtFinishCardInnerHtml;
  globalThis._smgmtCardHtml = _smgmtCardHtml;
  globalThis._smgmtCardActionBtnHtml = _smgmtCardActionBtnHtml;
  globalThis._smgmtRunningCardHtml = _smgmtRunningCardHtml;
  globalThis._smgmtRunningBoardBannerHtml = _smgmtRunningBoardBannerHtml;
  globalThis._smgmtBoardBannerPatch = _smgmtBoardBannerPatch;
  globalThis._smgmtRunningLevelText = _smgmtRunningLevelText;
  globalThis._smgmtRollupText = _smgmtRollupText;
  globalThis._smgmtTicketSize = _smgmtTicketSize;
  globalThis._smgmtTicketHasEstimate = _smgmtTicketHasEstimate;
  globalThis._smgmtUpdateColRollup = _smgmtUpdateColRollup;
  globalThis._smgmtTicketRowHtml = _smgmtTicketRowHtml;
  globalThis._smgmtRenderBacklog = _smgmtRenderBacklog;
  globalThis._smgmtBacklogTicketHtml = _smgmtBacklogTicketHtml;
  globalThis._smgmtAncestorMergeState = _smgmtAncestorMergeState;
  globalThis._smgmtAncestorCarrySummary = _smgmtAncestorCarrySummary;
  globalThis._smgmtAncestorTicketsHtml = _smgmtAncestorTicketsHtml;
  globalThis._smgmtAncestorRowHtml = _smgmtAncestorRowHtml;
  globalThis.smgmtToggleAncestor = smgmtToggleAncestor;
  globalThis._smgmtUpdateAncestorRow = _smgmtUpdateAncestorRow;
  globalThis.smgmtAddToDraft = smgmtAddToDraft;
  globalThis._boardSseOnInvalidated = _boardSseOnInvalidated;
  globalThis._boardSseOnVisible = _boardSseOnVisible;
  globalThis.smgmtPlanNextSprint = smgmtPlanNextSprint;
  globalThis._smgmtLoadPendingSignoff = _smgmtLoadPendingSignoff;
  globalThis._histNeedsActionCount = _histNeedsActionCount;
  globalThis._histServerAttentionCount = _histServerAttentionCount;
  globalThis._histLoadLedger = _histLoadLedger2;
  globalThis._histPrefetchLedger = _histPrefetchLedger;
  globalThis._histScanStale = _histScanStale2;
  globalThis._histCleanupStale = _histCleanupStale;
  globalThis._histToggleCard = _histToggleCard;
  globalThis._histToggleGroup = _histToggleGroup;
  globalThis._histToggleFold = _histToggleFold;
  globalThis._histFocusLabel = _histFocusLabel;
  globalThis._histStateChip = _histStateChip;
  globalThis._histRenderLedger = _histRenderLedger;
  globalThis._histToggleAgentTime = _histToggleAgentTime;
  globalThis._histToggleMetrics = _histToggleMetrics;
  globalThis._histResetLedgerCache = _histResetLedgerCache;
  globalThis._histToggleShowClosed = _histToggleShowClosed;
  globalThis._histSetStatusFilter = _histSetStatusFilter;
  globalThis._histLoadMore = _histLoadMore;
  globalThis._histSearchChange = _histSearchChange;
  globalThis._histToggleTidy = _histToggleTidy;
  globalThis._histForceRefresh = _histForceRefresh;
  globalThis._histSetTtlMin = _histSetTtlMin;
  globalThis._histBulkSignOff = _histBulkSignOff;
  globalThis._histRetryFailed = _histRetryFailed;
  globalThis._histToggleOlder = _histToggleOlder;
  globalThis._histBadgeCounts = _histBadgeCounts;
  globalThis._histClearStaleLabels = _histClearStaleLabels;
  globalThis._histIsLoading = _histIsLoading;
  globalThis._sHealthBuildHtml = _sHealthBuildHtml;
  globalThis._sHealthStripRender = _sHealthStripRender;
  globalThis.sprintHealthStripInit = sprintHealthStripInit2;
  globalThis._smgmtStaleEstimateHtml = _smgmtStaleEstimateHtml;
  globalThis._smgmtLoadPlanningInsights = _smgmtLoadPlanningInsights2;
  globalThis._smgmtEstVsActualSectionHtml = _smgmtEstVsActualSectionHtml;
  globalThis._smgmtToggleEstVsActual = _smgmtToggleEstVsActual;
  globalThis._smgmtLoadEstVsActual = _smgmtLoadEstVsActual2;
  globalThis.planRefreshShouldSkip = planRefreshShouldSkip;
  globalThis.planLastScrollAt = planLastScrollAt;
  planRefreshInit();

  // apps/dashboard/static/src/failures/failures.js
  async function fetchFailures(project, category) {
    let url = "/api/failures?project=" + encodeURIComponent(project);
    if (category)
      url += "&category=" + encodeURIComponent(category);
    const resp = await fetch(url);
    if (!resp.ok)
      throw new Error("HTTP " + resp.status);
    return resp.json();
  }
  function _escHtml(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function _normalizeTs(ts) {
    if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?$/.test(ts)) {
      return ts + "Z";
    }
    return ts;
  }
  function _fmtTs(ts) {
    if (!ts)
      return "";
    return fmtDate(_normalizeTs(String(ts))) || String(ts);
  }
  function _renderRows(rows) {
    if (!rows || rows.length === 0) {
      return '<tr><td colspan="7" class="fbox-empty">No failures</td></tr>';
    }
    return rows.map(function(r) {
      const issueLink = r.issue_number ? '<span class="fbox-issue">#' + _escHtml(r.issue_number) + "</span>" : "<span>\u2014</span>";
      const sprint = r.sprint_label ? _escHtml(r.sprint_label) : "\u2014";
      const agent = r.agent ? _escHtml(r.agent) : "\u2014";
      const category = r.category ? _escHtml(r.category) : "\u2014";
      const reason = r.reason ? '<span title="' + _escHtml(r.reason) + '">' + _escHtml(r.reason.length > 60 ? r.reason.slice(0, 60) + "\u2026" : r.reason) + "</span>" : "\u2014";
      const ts = _fmtTs(r.ts);
      const logCell = r.log_url ? '<a class="fbox-log-link" href="' + _escHtml(r.log_url) + '" target="_blank" rel="noopener">View log</a>' : "\u2014";
      return "<tr><td>" + issueLink + "</td><td>" + sprint + "</td><td>" + agent + '</td><td><span class="fbox-cat">' + category + "</span></td><td>" + reason + '</td><td class="fbox-ts">' + ts + "</td><td>" + logCell + "</td></tr>";
    }).join("");
  }
  function _setLoading(el, msg) {
    el.innerHTML = '<div class="fbox-state"><i class="ti ti-loader fbox-spinner"></i>' + _escHtml(msg) + "</div>";
  }
  function _setError(el, msg) {
    el.innerHTML = '<div class="fbox-state fbox-state-error"><i class="ti ti-alert-circle"></i>' + _escHtml(msg) + "</div>";
  }
  var _currentCategory = "";
  function _getProject() {
    return typeof _projectData !== "undefined" && _projectData ? _projectData.repo || "" : "";
  }
  function failuresInit() {
    const root2 = document.getElementById("fbox-root");
    if (!root2)
      return;
    const project = _getProject();
    if (!project) {
      _setError(root2, "No project selected.");
      return;
    }
    _setLoading(root2, "Loading failures\u2026");
    const cat = _currentCategory;
    fetchFailures(project, cat).then(function(rows) {
      root2.innerHTML = '<div class="fbox-table-wrap"><table class="fbox-table"><thead><tr><th>Issue</th><th>Sprint</th><th>Agent</th><th>Category</th><th>Reason</th><th>Time</th><th>Log</th></tr></thead><tbody id="fbox-tbody">' + _renderRows(rows) + "</tbody></table></div>";
    }).catch(function(_err) {
      _setError(root2, "Failed to load failures");
    });
  }
  function failuresCategoryChange(value) {
    _currentCategory = value || "";
    failuresInit();
  }

  // apps/dashboard/static/src/shell/shell-cache.js
  var shell_cache_exports = {};
  __export(shell_cache_exports, {
    CACHE_KEYS: () => CACHE_KEYS,
    OFFLINE_THRESHOLD: () => OFFLINE_THRESHOLD,
    cacheRead: () => cacheRead,
    cacheWrite: () => cacheWrite,
    createHealthTracker: () => createHealthTracker,
    refreshShell: () => refreshShell,
    renderFromCache: () => renderFromCache,
    setStaleHint: () => setStaleHint,
    staleHintText: () => staleHintText
  });

  // apps/dashboard/static/src/shell/refresh-state.js
  function headerFreshness(liveState2, staleText) {
    const live = liveState2 === "live";
    const paused = liveState2 === "offline" || liveState2 === "paused";
    return { showLive: live, staleText: paused ? staleText || "" : "" };
  }

  // apps/dashboard/static/src/shell/shell-cache.js
  var CACHE_KEYS = {
    sidebar: "commander.shell.sidebar",
    header: "commander.shell.header",
    tabs: "commander.shell.tabs"
  };
  var OFFLINE_THRESHOLD = 2;
  function _store2(storage) {
    if (storage)
      return storage;
    try {
      return globalThis.localStorage || null;
    } catch (_) {
      return null;
    }
  }
  function cacheRead(key, storage) {
    const s = _store2(storage);
    if (!s)
      return null;
    try {
      const raw = s.getItem(key);
      if (!raw)
        return null;
      const v = JSON.parse(raw);
      return v && typeof v === "object" && "data" in v ? v : null;
    } catch (_) {
      return null;
    }
  }
  function cacheWrite(key, data, ts, storage) {
    const s = _store2(storage);
    if (!s)
      return;
    try {
      s.setItem(key, JSON.stringify({ data, ts: ts == null ? Date.now() : ts }));
    } catch (_) {
    }
  }
  function renderFromCache(render, storage, slug2) {
    const sidebar = cacheRead(CACHE_KEYS.sidebar, storage);
    let header = cacheRead(CACHE_KEYS.header, storage);
    if (slug2 && header && !(header.data && header.data.slug === slug2))
      header = null;
    const tabs = cacheRead(CACHE_KEYS.tabs, storage);
    if (sidebar && render.sidebar)
      render.sidebar(sidebar.data);
    if (header && header.data && render.header)
      render.header(header.data);
    if (tabs && render.tabs)
      render.tabs(tabs.data);
    return !!(sidebar || header || tabs);
  }
  function staleHintText(ts, now) {
    if (!ts)
      return "";
    const mins = Math.max(0, Math.round(((now == null ? Date.now() : now) - ts) / 6e4));
    return mins < 1 ? "Showing last known data" : "Showing data from " + mins + " min ago";
  }
  var _lastStaleText = "";
  function setStaleHint(text) {
    if (typeof document === "undefined")
      return;
    _lastStaleText = text || "";
    const el = document.getElementById("shell-stale-hint");
    if (!el)
      return;
    const live = document.getElementById("proj-live");
    const state = live ? live.getAttribute("data-state") : "pending";
    const shown = headerFreshness(state, _lastStaleText).staleText;
    el.textContent = shown;
    el.hidden = !shown;
  }
  async function refreshShell({ fetchHome, slug: slug2, render, storage, now, onHealth }) {
    try {
      const data = await fetchHome();
      const projects = data.projects || [];
      const proj = projects.find((p) => p.slug === slug2) || null;
      cacheWrite(CACHE_KEYS.sidebar, projects, now, storage);
      if (proj)
        cacheWrite(CACHE_KEYS.header, proj, now, storage);
      cacheWrite(CACHE_KEYS.tabs, { ok: true }, now, storage);
      render.sidebar(projects);
      if (proj)
        render.header(proj);
      setStaleHint("");
      if (onHealth)
        onHealth(true);
      return true;
    } catch (_) {
      const cached = cacheRead(CACHE_KEYS.sidebar, storage);
      setStaleHint(cached ? staleHintText(cached.ts, now) : "");
      if (onHealth)
        onHealth(false);
      return false;
    }
  }
  function createHealthTracker(onChange, threshold = OFFLINE_THRESHOLD) {
    let failures = 0;
    let state = null;
    const set = (s) => {
      if (s === state)
        return;
      state = s;
      onChange(s);
    };
    return {
      report(ok) {
        if (ok) {
          failures = 0;
          set(true);
        } else {
          failures += 1;
          if (failures >= threshold)
            set(false);
        }
        return state;
      },
      get failures() {
        return failures;
      },
      get state() {
        return state;
      }
    };
  }

  // apps/dashboard/static/src/shell/resync.js
  var resync_exports = {};
  __export(resync_exports, {
    STALE_AFTER_MS: () => STALE_AFTER_MS,
    TICK_MS: () => TICK_MS,
    initResync: () => initResync,
    isStale: () => isStale,
    lastSyncedText: () => lastSyncedText,
    renderSyncedLine: () => renderSyncedLine,
    runResync: () => runResync,
    syncedToastText: () => syncedToastText
  });
  var STALE_AFTER_MS = 5 * 60 * 1e3;
  var TICK_MS = 30 * 1e3;
  function lastSyncedText(iso, now) {
    if (!iso)
      return "";
    const t = Date.parse(iso);
    if (Number.isNaN(t))
      return "";
    const mins = Math.max(0, Math.floor(((now == null ? Date.now() : now) - t) / 6e4));
    return mins < 1 ? "Last synced just now" : "Last synced " + mins + " min ago";
  }
  function isStale(iso, now) {
    const t = Date.parse(iso || "");
    if (Number.isNaN(t))
      return false;
    return (now == null ? Date.now() : now) - t > STALE_AFTER_MS;
  }
  function syncedToastText(res) {
    const n = (res.added || 0) + (res.changed || 0) + (res.removed || 0);
    return n === 0 ? "Already up to date" : "Synced " + n + " change" + (n === 1 ? "" : "s");
  }
  async function runResync({ project, button, fetchFn, toast, reload, onSynced, inline, clock, setTimeoutFn }) {
    if (button.disabled)
      return false;
    const idleLabel = button.textContent;
    let ok = false, resultLabel = "", isError = false;
    button.disabled = true;
    button.textContent = inline ? "\u27F3 Syncing\u2026" : "Syncing";
    button.setAttribute("aria-busy", "true");
    try {
      const resp = await fetchFn("/api/mirror/resync?project=" + encodeURIComponent(project), {
        method: "POST",
        headers: { "X-Commander-Client": "dashboard" }
      });
      let body = null;
      try {
        body = await resp.json();
      } catch (_) {
      }
      if (!resp.ok) {
        const retry = resp.headers && resp.headers.get && resp.headers.get("Retry-After");
        const reason = body && body.detail || (resp.status === 429 && retry ? "Retry in " + retry + "s" : "HTTP " + resp.status);
        throw new Error(reason);
      }
      if (!inline)
        toast(syncedToastText(body), "success");
      if (onSynced)
        onSynced(body.last_synced_at);
      if (reload)
        await reload();
      ok = true;
      if (inline) {
        const d = new Date(clock ? clock() : Date.now());
        const hh = String(d.getHours()).padStart(2, "0");
        const mm = String(d.getMinutes()).padStart(2, "0");
        resultLabel = "Synced " + hh + ":" + mm;
      }
    } catch (e) {
      const msg = e && e.message ? e.message : String(e);
      if (inline) {
        resultLabel = "Resync failed: " + msg;
        isError = true;
      } else
        toast("Resync failed: " + msg, "error");
    } finally {
      button.disabled = false;
      button.removeAttribute("aria-busy");
      if (inline && resultLabel) {
        button.textContent = resultLabel;
        if (button.classList)
          button.classList.toggle("is-error", isError);
        (setTimeoutFn || setTimeout)(() => {
          button.textContent = idleLabel;
          if (button.classList)
            button.classList.remove("is-error");
        }, isError ? 8e3 : 5e3);
      } else {
        button.textContent = idleLabel;
      }
    }
    return ok;
  }
  function renderSyncedLine(el, iso, now) {
    if (!el)
      return;
    const stale = isStale(iso, now);
    el.textContent = lastSyncedText(iso, now);
    el.classList.toggle("is-stale", stale);
    el.hidden = !el.textContent;
  }
  function initResync({ button, line, getProject, fetchFn, toast, reload, setIntervalFn, clock, inline }) {
    let iso = null;
    const now = () => clock ? clock() : Date.now();
    const paint = () => renderSyncedLine(line, iso, now());
    const timer = (setIntervalFn || setInterval)(paint, TICK_MS);
    button.addEventListener("click", () => {
      if (!getProject())
        return;
      runResync({
        project: getProject(),
        button,
        fetchFn,
        toast,
        reload,
        inline,
        clock,
        onSynced: (ts) => {
          iso = ts || iso;
          paint();
        }
      });
    });
    return {
      setSynced(ts) {
        if (ts) {
          iso = ts;
          paint();
        }
      },
      stop() {
        clearInterval(timer);
      }
    };
  }

  // apps/dashboard/static/src/shell/status-poller.js
  var STATUS_POLL_MS = 1e4;
  var MAX_IN_FLIGHT = 3;
  function createLimitedFetch(fetchImpl, max = MAX_IN_FLIGHT) {
    let inFlight = 0;
    const queue = [];
    const stats = { peak: 0, started: 0 };
    function pump() {
      while (inFlight < max && queue.length) {
        const job = queue.shift();
        inFlight++;
        stats.started++;
        if (inFlight > stats.peak)
          stats.peak = inFlight;
        Promise.resolve().then(() => fetchImpl(job.url, job.opts)).then(job.resolve, job.reject).finally(() => {
          inFlight--;
          pump();
        });
      }
    }
    function limitedFetch(url, opts) {
      return new Promise((resolve, reject) => {
        queue.push({ url, opts, resolve, reject });
        pump();
      });
    }
    limitedFetch.stats = stats;
    limitedFetch.inFlight = () => inFlight;
    return limitedFetch;
  }
  function runVersion(status, runId) {
    for (const p of status && status.projects || []) {
      const r = p && p.running;
      if (r && r.run_id === runId) {
        return [r.status, r.done, r.failed, r.running, r.queued, r.current_issue, r.current_step].join("|");
      }
    }
    return "ended";
  }
  function createStatusPoller({
    fetchFn = globalThis.fetch && globalThis.fetch.bind(globalThis),
    doc = globalThis.document,
    intervalMs = STATUS_POLL_MS,
    setIntervalFn = globalThis.setInterval,
    clearIntervalFn = globalThis.clearInterval,
    getProject = () => null
  } = {}) {
    const limitedFetch = createLimitedFetch(fetchFn);
    const subs = /* @__PURE__ */ new Set();
    const runCache = /* @__PURE__ */ new Map();
    let latest = null;
    let timer = null;
    let started = false;
    let refreshing = null;
    let lastError = false;
    const hidden = () => !!doc && doc.visibilityState === "hidden";
    const errSubs = /* @__PURE__ */ new Set();
    function notifyErr() {
      for (const fn of [...errSubs]) {
        try {
          fn();
        } catch (_) {
        }
      }
    }
    function onError(fn) {
      errSubs.add(fn);
      return () => errSubs.delete(fn);
    }
    async function refresh() {
      if (refreshing)
        return refreshing;
      refreshing = (async () => {
        try {
          const proj = getProject();
          const url = "/api/status" + (proj ? `?project=${encodeURIComponent(proj)}` : "");
          const r = await limitedFetch(url);
          if (!r || !r.ok) {
            lastError = true;
            notifyErr();
            return latest;
          }
          latest = await r.json();
          lastError = false;
          for (const fn of [...subs]) {
            try {
              fn(latest);
            } catch (_) {
            }
          }
        } catch (_) {
          lastError = true;
          notifyErr();
        }
        return latest;
      })().finally(() => {
        refreshing = null;
      });
      return refreshing;
    }
    function stopTimer() {
      if (timer !== null) {
        clearIntervalFn(timer);
        timer = null;
      }
    }
    function startTimer() {
      stopTimer();
      timer = setIntervalFn(() => {
        if (!hidden())
          refresh();
      }, intervalMs);
    }
    function onVisibility() {
      if (hidden()) {
        stopTimer();
        return;
      }
      refresh();
      startTimer();
    }
    function start() {
      if (started)
        return;
      started = true;
      if (doc && doc.addEventListener)
        doc.addEventListener("visibilitychange", onVisibility);
      if (!hidden()) {
        refresh();
        startTimer();
      }
    }
    function stop() {
      started = false;
      stopTimer();
      if (doc && doc.removeEventListener)
        doc.removeEventListener("visibilitychange", onVisibility);
    }
    function subscribe(fn) {
      subs.add(fn);
      if (latest) {
        try {
          fn(latest);
        } catch (_) {
        }
      }
      return () => subs.delete(fn);
    }
    async function dispatchRunCached(runId, { force = false } = {}) {
      if (!runId)
        return null;
      const version = runVersion(latest, runId);
      const hit = runCache.get(runId);
      if (hit && !force && (hit.pending || hit.version === version)) {
        return hit.pending ? hit.pending : hit.data;
      }
      const entry = hit || { version: null, data: null, pending: null };
      runCache.set(runId, entry);
      entry.pending = (async () => {
        try {
          const r = await limitedFetch(`/api/sprints/dispatch/${encodeURIComponent(runId)}`);
          if (r && r.ok) {
            entry.data = await r.json();
            entry.version = version;
          }
        } catch (_) {
        }
        return entry.data;
      })().finally(() => {
        entry.pending = null;
      });
      return entry.pending;
    }
    return {
      start,
      stop,
      refresh,
      subscribe,
      onError,
      getError: () => lastError,
      limitedFetch,
      dispatchRunCached,
      getLatest: () => latest,
      _isRunning: () => timer !== null
    };
  }
  var _shared = null;
  function getSharedStatusPoller() {
    if (!_shared) {
      _shared = createStatusPoller({
        // Phone: every project (the switcher on Plan/Run/Create lists them all).
        getProject: () => {
          try {
            if (globalThis.matchMedia && globalThis.matchMedia("(max-width:767px)").matches)
              return null;
          } catch (_) {
          }
          return typeof globalThis._snavRepo === "function" ? globalThis._snavRepo() : null;
        }
      });
    }
    return _shared;
  }

  // apps/dashboard/static/src/shared/provider-pill.js
  function providerPillHtml(provider, ref) {
    const r = ref || "provider.pill";
    if (provider === "ica") {
      return '<span class="chip ov-chip mono" data-ref="' + r + '" data-provider="ica" style="background:#F3E8FF;color:#6B21A8">claude-ica</span>';
    }
    if (provider === "subscription") {
      return '<span class="chip ov-chip mono" data-ref="' + r + '" data-provider="subscription" style="background:#FFEDD5;color:#9A3412">claude</span>';
    }
    return "";
  }

  // apps/dashboard/static/src/run/run-header.js
  var _esc8 = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  var ACTIVE = /* @__PURE__ */ new Set(["queued", "running"]);
  var STATUS_TEXT = {
    queued: "Queued",
    running: "Running",
    paused: "Paused",
    stopped: "Stopped",
    done: "Completed",
    failed: "Failed",
    interrupted: "Interrupted"
  };
  var SEG_COLOR = {
    done: "var(--green)",
    failed: "var(--red)",
    running: "var(--blue)",
    skipped: "var(--text-sub)",
    queued: "var(--border)"
  };
  function runStatusLabel(run, stopping = false) {
    if (!run)
      return "No active run";
    if (stopping && ACTIVE.has(run.status))
      return "Stopping";
    if (run.status === "running" && run.pause_pending)
      return "Running \xB7 pausing";
    return STATUS_TEXT[run.status] || String(run.status || "Unknown");
  }
  function startedByLabel(run) {
    const v = run && run.started_by;
    if (v === void 0 || v === null || String(v).trim() === "")
      return "Started by unknown";
    const t = String(v).trim();
    if (t.toLowerCase() === "autopilot")
      return "Started by Autopilot";
    return `Started by ${t.indexOf("claude-code") === 0 ? "Claude Code" : t}`;
  }
  function resumedLabel(run) {
    if (!run || !run.resumed_from)
      return "";
    const t = fmtClock(run.resumed_at || run.started_at);
    return t ? `resumed after restart ${t}` : "resumed after restart";
  }
  function isAutopilotRun(run) {
    return String(run && run.started_by || "").trim().toLowerCase() === "autopilot";
  }
  function retriesCount(run) {
    const n = Number(run && run.overnight_retries);
    return Number.isFinite(n) && n >= 0 ? n : 0;
  }
  function isOvernightRun(run) {
    const k = run && run.kind;
    return k === "overnight" || k === "queue";
  }
  function deriveSegments(run) {
    const list = run && run.ticket_statuses || [];
    return list.map((t) => ({ issue: t.issue, state: t.status }));
  }
  function deriveCounters(run) {
    const segs = deriveSegments(run);
    const c = { done: 0, failed: 0, skipped: 0, running: 0, queued: 0, total: segs.length };
    for (const s of segs)
      if (s.state in c)
        c[s.state] += 1;
    return c;
  }
  function countsLine(run) {
    const c = deriveCounters(run);
    const parts = [`${c.done} done`, `${c.failed} failed`, `${c.running} running`];
    if (c.skipped)
      parts.push(`${c.skipped} skipped`);
    parts.push(`${c.queued} queued`);
    return parts.join(" \xB7 ");
  }
  var _ms = (iso) => {
    const t = Date.parse(iso || "");
    return Number.isFinite(t) ? t : null;
  };
  function elapsedSeconds(run, now = Date.now()) {
    const t0 = _ms(run && run.started_at);
    if (t0 === null)
      return null;
    const t1 = _ms(run && run.finished_at) ?? now;
    return Math.max(0, (t1 - t0) / 1e3);
  }
  function remainingSeconds(run) {
    const per = {};
    for (const o of run && run.outcomes || []) {
      if (o && o.ok && Number.isFinite(Number(o.duration_s)))
        per[o.issue] = (per[o.issue] || 0) + Number(o.duration_s);
    }
    const vals = Object.values(per);
    if (!vals.length)
      return null;
    const c = deriveCounters(run);
    return vals.reduce((a, b) => a + b, 0) / vals.length * (c.running + c.queued);
  }
  function clockTime(iso) {
    return fmtClock(iso);
  }
  function skipLabel(run) {
    return run && run.current_issue != null ? `Skip #${run.current_issue}` : "Skip current ticket";
  }
  function sprintTitle(label) {
    const m = /^sprint-(\d+(?:\.\d+)?)$/.exec(label || "");
    return m ? `Sprint ${m[1]}` : String(label || "");
  }
  function controlStates(run, busy = {}) {
    const active = !!run && ACTIVE.has(run.status);
    const pausePending = !!run && (run.status === "paused" || !!run.pause_pending);
    const hasCurrent = !!run && run.status === "running" && run.current_issue != null;
    return {
      pause: { disabled: !active || pausePending || !!busy.pause, pressed: pausePending },
      skip: { disabled: !hasCurrent || !!busy.skip },
      stop: { disabled: !active || !!busy.stop }
    };
  }
  function overnightQueueLabel(q) {
    if (!q || typeof q !== "object")
      return "";
    const c = Number(q.completed), t = Number(q.total);
    if (!Number.isFinite(c) || !Number.isFinite(t) || t <= 0)
      return "";
    return `Overnight queue ${c}/${t}`;
  }
  function progressCount(run, c) {
    if (run && (run.ticket_statuses || []).length)
      return `${c.done}/${c.total}`;
    return progressText(run, c);
  }
  function summaryIssueHtml(run) {
    if (!run)
      return "";
    if (run.summary_issue_error) {
      return `<div class="run-hdr-error" data-ref="run.header.summary-error" role="alert">Sprint summary issue: ${_esc8(run.summary_issue_error)}</div>`;
    }
    if (run.summary_issue_url) {
      return `<div class="run-hdr-note" data-ref="run.header.summary-link"><a href="${_esc8(run.summary_issue_url)}" target="_blank" rel="noopener">Sprint summary #${_esc8(run.summary_issue_number)}</a></div>`;
    }
    return "";
  }
  function sprintFailureHtml(run) {
    const sf = run && run.sprint_failure;
    if (!sf || !sf.message)
      return "";
    const link = run.run_id && sf.log_path ? ` <a class="run-hdr-sf-log" data-ref="run.header.sprint-failure-log" target="_blank" rel="noopener" href="/api/sprints/dispatch/${encodeURIComponent(run.run_id)}/sprint-log">Log</a>` : "";
    const tests = Array.isArray(run.sprint_failure_tests) ? run.sprint_failure_tests : [];
    const list = tests.length ? `<ul class="run-hdr-sf-tests" data-ref="run.header.sprint-failure-tests">` + tests.slice(0, 20).map((t) => `<li class="mono">${_esc8(t)}</li>`).join("") + (tests.length > 20 ? `<li>and ${tests.length - 20} more (see log)</li>` : "") + `</ul>` : "";
    return `<div class="run-hdr-error" data-ref="run.header.sprint-failure" role="alert">${_esc8(sf.message)}${link}${list}</div>`;
  }
  function runHeaderHtml(run, opts = {}) {
    const { busy = {}, error = "", stopping = false, queue = null } = opts;
    const queueText = overnightQueueLabel(queue);
    const c = deriveCounters(run);
    const st = controlStates(run, busy);
    const all = deriveSegments(run);
    const segs = ["done", "failed", "running", "skipped", "queued"].map((state) => {
      const items = all.filter((s) => (s.state in SEG_COLOR ? s.state : "queued") === state);
      if (!items.length)
        return "";
      const w = items.length / all.length * 100;
      return `<span class="run-hdr-group" data-state="${state}" data-width="${w.toFixed(2)}" style="display:flex;width:${w.toFixed(4)}%">` + items.map((s) => `<span class="run-hdr-seg" data-state="${_esc8(s.state)}" data-issue="${_esc8(s.issue)}" style="flex:1;background:${SEG_COLOR[state]}"></span>`).join("") + `</span>`;
    }).join("");
    const now = opts.now ?? Date.now();
    const el = run ? elapsedSeconds(run, now) : null;
    const rem = run && ACTIVE.has(run.status) ? remainingSeconds(run) : null;
    const started = run ? clockTime(run.started_at) : "";
    const child = run && c.failed ? childSprintLabel(run.sprint_label) : "";
    const label = run ? _esc8(run.sprint_label || "") : "";
    const btn = (ref, text, s, extra = "") => `<button class="btn run-hdr-btn" type="button" data-ref="${ref}" data-action="${ref.split(".").pop()}"${s.disabled ? " disabled" : ""}${s.pressed ? ' aria-pressed="true"' : ""}${extra}>${text}</button>`;
    return `<section class="card run-hdr" data-ref="run.header"><div class="run-hdr-top"><span class="chip run-hdr-status" data-ref="run.header.status" data-status="${_esc8(run ? run.status : "none")}">${_esc8(runStatusLabel(run, stopping))}</span><h2 class="run-hdr-sprint" data-ref="run.header.sprint">${_esc8(run ? sprintTitle(run.sprint_label) : "")}</h2>` + (run && ACTIVE.has(run.status) ? providerPillHtml(run.provider, "run.header.provider") : "") + (queueText ? `<span class="chip" data-ref="run.header.overnight-queue">${_esc8(queueText)}</span>` : "") + (run ? `<span class="chip" data-ref="run.header.started-by">${_esc8(startedByLabel(run))}${started ? isAutopilotRun(run) ? ` ${_esc8(started)}` : ` at ${_esc8(started)}` : ""}</span>` + (resumedLabel(run) ? `<span class="chip" data-ref="run.header.resumed">${_esc8(resumedLabel(run))}</span>` : "") + (isOvernightRun(run) ? `<span class="chip" data-ref="run.header.retries">Overnight \xB7 retries used <b>${retriesCount(run)}</b></span>` : "") : "") + `<div class="run-hdr-controls">` + btn("run.header.pause", st.pause.pressed ? "Pausing after current ticket" : "Pause after current ticket", st.pause) + btn("run.header.skip", _esc8(skipLabel(run)), st.skip) + btn("run.header.stop", "Stop", st.stop) + `</div></div><div class="run-hdr-barrow"><div class="run-hdr-bar" data-ref="run.header.progress">${segs}</div><span class="mono" data-ref="run.header.progress-count">${progressCount(run, c)}</span>` + (run && c.total ? `<span class="chip" data-ref="run.header.wrapup-chip">+ wrap-up</span>` : "") + `</div><div class="run-hdr-counters" data-ref="run.header.counters">${_esc8(countsLine(run))}</div>` + (run ? `<div class="run-hdr-meta" data-ref="run.header.meta">` + (el !== null ? `<span data-ref="run.header.elapsed">Elapsed ${_esc8(fmtDuration(Math.round(el / 60) * 60))}</span>` : "") + (rem !== null ? `<span data-ref="run.header.remaining">Est. remaining ~${_esc8(fmtDuration(Math.round(rem / 60) * 60))}</span>` : "") + (run.sprint_branch ? `<span class="mono" data-ref="run.header.branch">${_esc8(run.sprint_branch)}</span>` : "") + (run.run_id ? `<span class="mono" data-ref="run.header.run-id">${_esc8(run.run_id)}</span>` : "") + `</div>` : "") + (child ? `<div class="run-hdr-note" data-ref="run.header.retry-note">Retry collects failed tickets into ${_esc8(sprintTitle(child))} and runs after this sprint finishes.</div>` : "") + `<div class="run-hdr-error" data-ref="run.header.error" role="alert"${error ? "" : " hidden"}>${_esc8(error)}</div>` + sprintFailureHtml(run) + summaryIssueHtml(run) + `</section>`;
  }
  var _s3 = { queue: null, run: null, busy: {}, error: "", stopping: false, runId: null, pending: false };
  function _mount3() {
    return typeof document !== "undefined" ? document.getElementById("run-header-mount") : null;
  }
  function _paint4() {
    const m = _mount3();
    if (!m)
      return;
    m.innerHTML = runPlaceholderHtml(_s3.pending ? "loading" : runLoadState(), "header") ?? runHeaderHtml(_s3.run, _s3);
  }
  async function _fetchRun(runId, f = globalThis.fetch) {
    const r = await f(`/api/sprints/dispatch/${encodeURIComponent(runId)}`);
    if (!r.ok)
      throw new Error(`HTTP ${r.status}`);
    return r.json();
  }
  async function runHeaderUpdate(live, f = globalThis.fetch) {
    const cs = globalThis.commanderStatus;
    const st = cs && cs.getLatest ? cs.getLatest() : null;
    _s3.queue = st && st.overnight_queue || null;
    const runId = live && live.dispatch && live.dispatch.run_id;
    if (runLoadState() !== "ready") {
      _paint4();
      return;
    }
    if (!runId) {
      _s3.run = null;
      _s3.runId = null;
      _s3.stopping = false;
      _paint4();
      return;
    }
    _s3.runId = runId;
    _s3.pending = !_s3.run;
    if (_s3.pending)
      _paint4();
    try {
      _s3.run = cs && cs.dispatchRunCached ? await cs.dispatchRunCached(runId) || _s3.run : await _fetchRun(runId, f);
      if (_s3.run && !ACTIVE.has(_s3.run.status))
        _s3.stopping = false;
    } catch (_) {
    }
    _s3.pending = false;
    _paint4();
  }
  async function runHeaderAction(action, f = globalThis.fetch) {
    if (!_s3.runId || _s3.busy[action])
      return;
    const url = `/api/sprints/dispatch/${encodeURIComponent(_s3.runId)}/${action === "stop" ? "stop" : action}`;
    _s3.busy[action] = true;
    _s3.error = "";
    _paint4();
    try {
      const r = await f(url, { method: "POST" });
      if (!r.ok) {
        let msg = `HTTP ${r.status}`;
        try {
          const j = await r.json();
          if (j && j.detail)
            msg = String(j.detail);
        } catch (_) {
        }
        throw new Error(msg);
      }
      if (action === "stop")
        _s3.stopping = true;
      _s3.run = await _fetchRun(_s3.runId, f).catch(() => _s3.run);
    } catch (e) {
      _s3.error = `Could not ${action}: ${e.message}`;
    } finally {
      _s3.busy[action] = false;
      _paint4();
    }
  }
  function runHeaderInit(doc = globalThis.document) {
    if (!doc || doc.__runHeaderInit)
      return;
    doc.__runHeaderInit = true;
    const cs = globalThis.commanderStatus;
    if (cs && cs.onError)
      cs.onError(() => _paint4());
    doc.addEventListener("click", (e) => {
      if (e.target.closest && e.target.closest(".run-retry-load") && cs && cs.refresh)
        cs.refresh();
    });
    doc.addEventListener("click", (e) => {
      const b = e.target.closest && e.target.closest('[data-ref="run.header"] .run-hdr-btn');
      if (b && !b.disabled)
        runHeaderAction(b.dataset.action);
    });
    _paint4();
  }

  // apps/dashboard/static/src/autopilot/night.js
  var TOKEN_KEY3 = "commander_api_token";
  var _esc9 = (s) => String(s == null ? "" : s).replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]
  );
  var COLORS2 = ["#3B82F6", "#8B5CF6", "#F59E0B", "#10B981", "#EC4899", "#06B6D4"];
  var LEVELS = {
    infra: ["Infra", "#F4F4F5", "#3F3F46"],
    gate: ["Gate", "#F4F4F5", "#3F3F46"],
    quarantine: ["Quarantine", "#E0E7FF", "#3730A3"],
    revert: ["Revert", "#FEE2E2", "#991B1B"],
    retry: ["Retry", "#FEF3C7", "#92400E"],
    fixer: ["Fixer", "#DCFCE7", "#166534"],
    park: ["Park", "#FEF3C7", "#92400E"],
    rebase: ["Rebase", "#F4F4F5", "#3F3F46"]
  };
  var REPAIR_LIMIT = 7;
  var slug = (p) => String(p || "").split("/").pop();
  var num = (l) => (/(\d+(?:\.\d+)?)$/.exec(l || "") || [, l || ""])[1];
  function hhmm3(iso) {
    const d = new Date(iso);
    if (!iso || Number.isNaN(d.getTime()))
      return "";
    return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
  }
  var isLive = (run) => !!run && (run.status === "running" || run.status === "paused" || run.status === "stopping");
  function stopReason(run) {
    if (run.status === "stopped")
      return "stopped by you";
    const q = (run.queues || []).find((x) => x.stop_reason);
    if (!q)
      return "every queue empty";
    if (q.stop_reason === "stop_at")
      return "stop time";
    if (q.stop_reason === "usage_pause")
      return "usage " + ((run.policy || {}).usage_pause_pct || 90) + "%";
    return "queue stopped: " + q.stop_reason;
  }
  function headerTitle(run) {
    if (isLive(run))
      return "Running \xB7 until " + (hhmm3(run.stop_at) || "stop time");
    return "Finished " + (hhmm3(run.finished_at) || "") + " \xB7 " + stopReason(run);
  }
  function figures(run) {
    const sprints = (run.queues || []).flatMap((q) => q.sprints || []);
    const merged = sprints.filter((s) => s.state === "done");
    const parked = parkedRows(run);
    const ticketsTotal = sprints.reduce((n, s) => n + (s.tickets || []).length, 0);
    const ticketsMerged = sprints.reduce((n, s) => n + (s.merged || []).length, 0);
    const a = new Date(run.started_at), b = run.finished_at ? new Date(run.finished_at) : /* @__PURE__ */ new Date();
    const mins = Number.isNaN(a.getTime()) ? 0 : Math.max(0, Math.floor((b - a) / 6e4));
    const usage = Object.entries(run.usage || {}).map(([k, v]) => k + " " + v).join(" \xB7 ");
    return {
      sprintsMerged: merged.length,
      sprintsTotal: sprints.length,
      ticketsMerged,
      ticketsTotal,
      parked: parked.length,
      repairs: (run.actions || []).length || run.repairs_count || 0,
      duration: Math.floor(mins / 60) + "h " + mins % 60 + "m",
      usage
    };
  }
  function summaryText(run) {
    const f = figures(run);
    const live = isLive(run);
    return `<b>${f.sprintsMerged} of ${f.sprintsTotal} sprints ${live ? "merged so far" : "merged into develop"}.</b> ${f.ticketsMerged} of ${f.ticketsTotal} tickets made it in. ${f.parked} ticket${f.parked === 1 ? " is" : "s are"} parked and need${f.parked === 1 ? "s" : ""} you, and ${f.sprintsMerged} sprint${f.sprintsMerged === 1 ? " is" : "s are"} waiting for your UAT sign-off.`;
  }
  function signoffRows(run) {
    return (run.queues || []).flatMap((q, i) => (q.sprints || []).filter((s) => s.state === "done").map((s) => ({
      project: q.project,
      sprint: s.label,
      color: COLORS2[i % COLORS2.length],
      merged: (s.merged || []).length,
      total: (s.tickets || []).length,
      pr: s.pr || null,
      signed: !!s.signed_off
    })));
  }
  function parkedRows(run) {
    const out = [];
    for (const q of run.queues || []) {
      for (const s of q.sprints || []) {
        const reason = s.detail || s.stop_reason || (s.needs_human && s.needs_human.length ? "needs a human" : "failed");
        if ((s.failed || []).length) {
          for (const t of s.failed)
            out.push({ project: q.project, sprint: s.label, ticket: t, reason, human: (s.needs_human || []).includes(t) });
        } else if (s.state === "parked") {
          out.push({ project: q.project, sprint: s.label, ticket: null, reason, human: true });
        }
      }
    }
    return out;
  }
  function repairWhere(a) {
    return [slug(a.project), a.sprint ? num(a.sprint) : "", a.ticket ? "#" + a.ticket : ""].filter(Boolean).join(" \xB7 ");
  }
  function repairWhat(a) {
    const d = a.detail || {};
    return d.text ? String(d.text) : "Autopilot " + (a.kind || "repair");
  }
  function timelineLanes(run, now = /* @__PURE__ */ new Date()) {
    const t0 = new Date(run.started_at).getTime();
    const end = run.finished_at ? new Date(run.finished_at).getTime() : now.getTime();
    const stop = run.stop_at ? new Date(run.stop_at).getTime() : 0;
    const t1 = Math.max(end, isLive(run) && stop > end ? stop : 0, t0 + 6e4);
    const span = t1 - t0;
    const pct = (t) => Math.min(100, Math.max(0, (t - t0) / span * 100));
    const actions = run.actions || [];
    const lanes = (run.queues || []).map((q, qi) => {
      let cursor = t0;
      const blocks = [];
      for (const s of q.sprints || []) {
        if (s.state === "queued")
          continue;
        const fin = s.merged_at ? new Date(s.merged_at).getTime() : end;
        const to = Math.max(fin, cursor);
        const dots = actions.filter((a) => a.project === q.project && a.sprint === s.label);
        blocks.push({
          label: s.label,
          left: pct(cursor),
          width: Math.max(pct(to) - pct(cursor), 4),
          merged: (s.merged || []).length,
          total: (s.tickets || []).length,
          state: s.state,
          dots
        });
        cursor = to;
      }
      return { project: q.project, color: COLORS2[qi % COLORS2.length], blocks };
    });
    const ticks = [];
    const first = new Date(t0);
    first.setMinutes(0, 0, 0);
    for (let t = first.getTime() + 36e5; t < t1; t += 36e5)
      ticks.push(hhmm3(new Date(t).toISOString()));
    return { lanes, start: hhmm3(run.started_at), ticks, end: hhmm3(new Date(t1).toISOString()) };
  }
  var chip = (txt, bg, fg) => `<span class="chip" style="background:${bg};color:${fg}">${_esc9(txt)}</span>`;
  var CSS3 = `<style>
.apn .btn{font:500 13px Inter,system-ui,sans-serif;height:32px;padding:0 12px;border-radius:7px;border:1px solid var(--border);background:var(--surface);color:var(--text);display:inline-flex;align-items:center;gap:6px;cursor:pointer;text-decoration:none}
.apn .btn.sm{height:28px;padding:0 10px;font-size:12px}.apn .btn.pri{background:var(--text);color:var(--bg);border-color:var(--text)}
.apn .card{background:var(--surface);border:1px solid var(--border);border-radius:10px}
.apn .chip{font:500 11px Inter,sans-serif;padding:2px 8px;border-radius:999px;white-space:nowrap}
.apn .h{font-size:14px;font-weight:600;margin:0}.apn .row{display:flex;align-items:center;gap:10px;padding:10px 16px;border-top:1px solid var(--border)}
.apn .grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}
.apn .blk{position:absolute;top:6px;bottom:6px;border-radius:6px;color:#fff;font:600 11px Inter,sans-serif;padding:0 8px;display:flex;align-items:center;gap:6px;overflow:hidden;white-space:nowrap}
.apn th{font:600 11px Inter,sans-serif;color:var(--text-sub);text-align:left;padding:8px 12px;border-bottom:1px solid var(--border)}
.apn td{padding:9px 12px;border-bottom:1px solid var(--border);vertical-align:top}.apn .mono{font-family:ui-monospace,Menlo,monospace}
@media(max-width:800px){.apn .grid2{grid-template-columns:1fr}.apn .figs{grid-template-columns:repeat(2,minmax(0,1fr))!important}}
</style>`;
  function headerHtml(run) {
    const a = hhmm3(run.started_at);
    return `<header data-ref="ap.report.header" style="display:flex;align-items:flex-end;gap:12px;flex-wrap:wrap"><div><div style="font-size:12px;color:var(--text-sub)">Autopilot${a ? " \xB7 started " + _esc9(a) : ""}</div><h1 style="margin:2px 0 0;font-size:22px">${_esc9(headerTitle(run))}</h1></div><div style="margin-left:auto;display:flex;gap:8px"><button class="btn" type="button" data-act="copy">Copy report</button><button class="btn" type="button" data-act="again">Run overnight again</button></div></header>`;
  }
  function reportHtml(run) {
    const f = figures(run);
    const fig = (v, l, c = "") => `<div><div style="font-size:24px;font-weight:700;${c ? "color:" + c : ""}">${_esc9(v)}</div><div style="font-size:12px;color:var(--text-sub)">${_esc9(l)}</div></div>`;
    return `<section data-ref="ap.report" class="card" style="padding:18px 20px;display:flex;flex-direction:column;gap:14px"><p style="margin:0;font-size:16px;line-height:1.5">${summaryText(run)}</p><div class="figs" style="display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px">` + fig(`${f.sprintsMerged}/${f.sprintsTotal}`, "sprints merged") + fig(`${f.ticketsMerged}/${f.ticketsTotal}`, "tickets merged") + fig(f.parked, "parked \xB7 need you", f.parked ? "#B45309" : "") + fig(f.repairs, "automatic repairs", "#4338CA") + fig(f.duration, f.usage || "usage not recorded") + `</div></section>`;
  }
  function signoffHtml(run) {
    const rows = signoffRows(run);
    return `<section data-ref="ap.signoff" class="card" style="overflow:hidden"><div style="padding:12px 16px;display:flex;align-items:center"><h2 class="h">Waiting for your UAT sign-off</h2><span class="chip" style="margin-left:8px;background:#DBEAFE;color:#1E40AF">${rows.length}</span></div>` + (rows.length ? rows.map((r) => `<div class="row" data-project="${_esc9(r.project)}" data-sprint="${_esc9(r.sprint)}"><span style="width:8px;height:8px;border-radius:2px;background:${r.color}"></span><b>Sprint ${_esc9(num(r.sprint))}</b><span style="color:var(--text-sub)">${r.merged}/${r.total}${r.pr ? " \xB7 PR " + _esc9(r.pr) : ""}</span><div style="margin-left:auto;display:flex;gap:6px"><a class="btn sm" href="/project/${encodeURIComponent(slug(r.project))}" data-ref="ap.signoff.open">Open UAT</a>` + (r.signed ? chip("Signed off", "#DCFCE7", "#166534") : `<button class="btn sm pri" type="button" data-act="signoff">Sign off</button>`) + `</div></div>`).join("") : `<div class="row" style="color:var(--text-sub)">Nothing waiting yet.</div>`) + `</section>`;
  }
  function parkedHtml(run) {
    const rows = parkedRows(run);
    return `<section data-ref="ap.parked" class="card" style="overflow:hidden"><div style="padding:12px 16px;display:flex;align-items:center"><h2 class="h">Parked \xB7 need you</h2><span class="chip" style="margin-left:8px;background:#FEF3C7;color:#92400E">${rows.length}</span></div>` + (rows.length ? rows.map((r) => `<div class="row" style="align-items:flex-start" data-project="${_esc9(r.project)}" data-sprint="${_esc9(r.sprint)}" data-ticket="${_esc9(r.ticket)}"><span class="mono" style="color:var(--text-sub)">${r.ticket ? "#" + _esc9(r.ticket) : "sprint"}</span><div style="flex:1;min-width:0"><b>${r.ticket ? "Ticket #" + _esc9(r.ticket) : "Sprint " + _esc9(num(r.sprint))}</b><div style="font-size:12px;color:var(--text-sub);margin-top:2px">Sprint ${_esc9(num(r.sprint))} \xB7 ${_esc9(r.reason)}</div></div>` + (r.ticket && !r.human ? `<button class="btn sm" type="button" data-act="retry">Retry</button>` : `<a class="btn sm" href="/project/${encodeURIComponent(slug(r.project))}" data-ref="ap.parked.open">Open</a>`) + `</div>`).join("") : `<div class="row" style="color:var(--text-sub)">Nothing parked.</div>`) + `</section>`;
  }
  function timelineHtml(run, now = /* @__PURE__ */ new Date()) {
    const t = timelineLanes(run, now);
    return `<section data-ref="ap.timeline" class="card" style="padding:14px 18px"><div style="display:flex;align-items:center;margin-bottom:10px"><h2 class="h">The night</h2><span style="margin-left:10px;font-size:12px;color:var(--text-sub)">one lane per project \xB7 dots are repairs</span></div><div style="display:grid;grid-template-columns:100px minmax(0,1fr);gap:8px 12px;align-items:center"><span></span><div class="mono" style="display:flex;justify-content:space-between;font-size:11px;color:var(--text-sub)"><span>${_esc9(t.start)}</span>${t.ticks.map((x) => `<span>${_esc9(x)}</span>`).join("")}<span>${_esc9(t.end)}</span></div>` + t.lanes.map((l) => `<b>${_esc9(slug(l.project))}</b><div style="position:relative;height:38px;background:var(--surface-2);border-radius:8px">` + l.blocks.map((b) => `<div class="blk" data-ref="ap.timeline.block" data-sprint="${_esc9(b.label)}" style="left:${b.left.toFixed(1)}%;width:${b.width.toFixed(1)}%;background:${l.color}">${_esc9(num(b.label))} \xB7 ${b.merged}/${b.total}` + b.dots.map((a) => `<span data-ref="ap.timeline.dot" title="${_esc9(repairWhat(a))}" style="width:7px;height:7px;border-radius:50%;background:#E0E7FF;flex:none"></span>`).join("") + `</div>`).join("") + `</div>`).join("") + `</div></section>`;
  }
  function repairsHtml2(actions, showAll = false) {
    const list = actions || [];
    const shown = showAll ? list : list.slice(0, REPAIR_LIMIT);
    return `<section data-ref="ap.repairs" class="card" style="overflow:hidden"><div style="padding:12px 16px;display:flex;align-items:center"><h2 class="h">Automatic repairs</h2><span class="chip" style="margin-left:8px;background:#E0E7FF;color:#3730A3">${list.length}</span><span style="margin-left:auto;font-size:12px;color:var(--text-sub)">all committed on the sprint branch \xB7 undo reverses the change</span></div><div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse"><thead><tr><th>Time</th><th>Where</th><th>Level</th><th>What happened</th><th>Evidence</th><th></th></tr></thead><tbody>` + (shown.length ? shown.map((a) => {
      const [name, bg, fg] = LEVELS[a.kind] || [a.kind || "Repair", "#F4F4F5", "#3F3F46"];
      const link = (a.evidence_links || [])[0];
      const href = link && typeof link === "object" ? link.url || link.href : link;
      const undone = !!a.undone_at;
      return `<tr data-id="${_esc9(a.id)}"><td class="mono">${_esc9(hhmm3(a.created_at))}</td><td>${_esc9(repairWhere(a))}</td><td>${chip(name, bg, fg)}</td><td>${_esc9(repairWhat(a))}${undone ? " \xB7 undone" : ""}</td><td>${href ? `<a href="${_esc9(href)}" target="_blank" rel="noopener" data-ref="ap.repairs.evidence">${_esc9(a.kind === "quarantine" ? "proof run" : "log")}</a>` : ""}</td><td>${a.undoable && !undone ? `<button class="btn sm" type="button" data-act="undo" data-action-id="${_esc9(a.id)}">Undo</button>` : ""}</td></tr>`;
    }).join("") : `<tr><td colspan="6" style="color:var(--text-sub)">No repairs.</td></tr>`) + `</tbody></table></div>` + (list.length > REPAIR_LIMIT ? `<div style="padding:10px 16px;font-size:12px;color:var(--text-sub);border-top:1px solid var(--border)">` + (showAll ? `Showing all ${list.length} \xB7 <a href="#" data-act="less">show fewer</a>` : `Showing ${REPAIR_LIMIT} of ${list.length} \xB7 <a href="#" data-act="more">show all</a>`) + `</div>` : "") + `</section>`;
  }
  function emptyHtml() {
    return `<section data-ref="ap.empty" class="card" style="padding:28px;text-align:center"><p style="margin:0 0 14px;font-size:15px">No autopilot run yet.</p><button class="btn pri" type="button" data-act="again">Run overnight</button></section>`;
  }
  function pageHtml(run, actions, opts = {}) {
    if (!run)
      return CSS3 + emptyHtml();
    const withActions = { ...run, actions };
    return CSS3 + headerHtml(withActions) + reportHtml(withActions) + `<div class="grid2">${signoffHtml(withActions)}${parkedHtml(withActions)}</div>` + timelineHtml(withActions, opts.now) + repairsHtml2(actions, !!opts.showAll);
  }
  function _token2() {
    try {
      return globalThis.localStorage.getItem(TOKEN_KEY3) || "";
    } catch (_) {
      return "";
    }
  }
  async function _post3(f, url, body) {
    const headers = { "Content-Type": "application/json" };
    if (_token2())
      headers.Authorization = "Bearer " + _token2();
    const r = await f(url, { method: "POST", headers, body: body ? JSON.stringify(body) : void 0 });
    if (!r.ok) {
      let msg = "HTTP " + r.status;
      try {
        const j = await r.json();
        if (j && j.detail)
          msg = String(j.detail);
      } catch (_) {
      }
      throw new Error(msg);
    }
    return r;
  }
  function runIdFromPath(pathname) {
    const m = /^\/autopilot\/([^/]+)\/?$/.exec(pathname || "");
    return m ? decodeURIComponent(m[1]) : null;
  }
  function mountNight(root2, deps = {}) {
    const f = deps.fetch || ((...a) => globalThis.fetch(...a));
    const pathname = deps.pathname || globalThis.location && globalThis.location.pathname || "/autopilot";
    const id = runIdFromPath(pathname);
    const st = { run: null, actions: [], showAll: false, error: "", timer: null };
    const paint = () => {
      root2.innerHTML = pageHtml(st.run, st.actions, { showAll: st.showAll }) + (st.error ? `<div role="alert" style="color:var(--red);font-size:12px;margin-top:10px">${_esc9(st.error)}</div>` : "");
    };
    async function load() {
      try {
        const r = await f(id ? "/api/autopilot/" + encodeURIComponent(id) : "/api/autopilot/latest");
        if (!r.ok)
          throw new Error("HTTP " + r.status);
        st.run = await r.json() || null;
        if (st.run) {
          const a = await f("/api/autopilot/" + encodeURIComponent(st.run.autopilot_id) + "/actions?limit=500");
          if (a.ok)
            st.actions = (await a.json()).actions || [];
        }
        st.error = "";
      } catch (e) {
        st.error = "Could not load the night: " + e.message;
      }
      paint();
      if (st.run && isLive(st.run) && !st.timer)
        st.timer = setInterval(load, deps.pollMs || 1e4);
      else if ((!st.run || !isLive(st.run)) && st.timer) {
        clearInterval(st.timer);
        st.timer = null;
      }
    }
    root2.addEventListener("click", async (e) => {
      const t = e.target.closest && e.target.closest("[data-act]");
      if (!t)
        return;
      const act = t.getAttribute("data-act");
      const row = t.closest("[data-project]");
      if (act === "more" || act === "less") {
        e.preventDefault();
        st.showAll = act === "more";
        return paint();
      }
      if (act === "again") {
        if (typeof globalThis.smgmtOpenRunOvernight === "function")
          globalThis.smgmtOpenRunOvernight();
        return;
      }
      try {
        if (act === "copy") {
          const r = await f("/api/autopilot/" + encodeURIComponent(st.run.autopilot_id) + "/report");
          await globalThis.navigator.clipboard.writeText((await r.json()).markdown || "");
          t.textContent = "Copied";
          return;
        }
        if (act === "signoff") {
          const confirmFn = deps.confirm || globalThis.confirm;
          const sprint = row.getAttribute("data-sprint"), project = row.getAttribute("data-project");
          let _pv = null;
          try {
            _pv = await (await f(`/api/sprints/${encodeURIComponent(sprint)}/uat-preview?project=${encodeURIComponent(project)}`)).json();
          } catch (_) {
            _pv = null;
          }
          const _close = _pv && typeof _pv.count === "number" ? `Close ${_pv.count} ticket${_pv.count !== 1 ? "s" : ""}` : "Close its UAT tickets";
          const _move = _pv && _pv.move_count ? `, Move ${_pv.move_count} to backlog` : "";
          if (confirmFn && !confirmFn(`Sign off ${sprint}? ${_close}${_move}.`))
            return;
          await _post3(f, `/api/sprints/${encodeURIComponent(sprint)}/uat-signoff`, { project });
          for (const q of st.run.queues)
            for (const s of q.sprints)
              if (q.project === project && s.label === sprint)
                s.signed_off = true;
          return paint();
        }
        if (act === "retry") {
          await _post3(
            f,
            `/api/sprints/${encodeURIComponent(row.getAttribute("data-sprint"))}/retry-child`,
            { project: row.getAttribute("data-project"), tickets: [Number(row.getAttribute("data-ticket"))] }
          );
          return load();
        }
        if (act === "undo") {
          e.preventDefault();
          await _post3(f, `/api/repairs/${encodeURIComponent(t.getAttribute("data-action-id"))}/undo`);
          return load();
        }
      } catch (err) {
        st.error = "Could not " + act + ": " + err.message;
        paint();
      }
    });
    load();
    return { load, state: st, stop() {
      if (st.timer)
        clearInterval(st.timer);
    } };
  }

  // apps/dashboard/static/src/run/run-log-events.js
  var _esc10 = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  var ACTIVE2 = /* @__PURE__ */ new Set(["queued", "running"]);
  var POLL_MS = 3e3;
  var BOTTOM_SLACK_PX = 8;
  function isAtBottom(el, slack = BOTTOM_SLACK_PX) {
    return el.scrollHeight - el.scrollTop - el.clientHeight <= slack;
  }
  function nextScrollTop(wasFollowing, scrollHeight) {
    return wasFollowing ? scrollHeight : null;
  }
  function logTarget(run) {
    if (!run || !ACTIVE2.has(run.status))
      return null;
    if (run.current_issue == null || !run.current_step || !run.sprint_label)
      return null;
    return { runId: run.run_id, sprint: run.sprint_label, issue: run.current_issue, agent: run.current_step };
  }
  var _seg = (v) => encodeURIComponent(String(v));
  var _logUrl = (t, tail) => `/api/sprints/dispatch/${_seg(t.runId)}/log?issue=${_seg(t.issue)}&step=${_seg(t.agent)}&tail=${tail}`;
  function tailUrl(t) {
    return _logUrl(t, 200);
  }
  function fullLogUrl(t) {
    return _logUrl(t, 1e5);
  }
  var EVENT_LABEL = { dispatched: "Dispatched by", babysitter_reset: "Babysitter reset", heartbeat_expired: "Heartbeat expired", timeout: "Timed out", failure: "Failure" };
  var EVENT_STYLE = {
    dispatched: "background:var(--blue-bg);color:var(--blue)",
    babysitter_reset: "background:var(--amber-bg);color:var(--amber)",
    heartbeat_expired: "background:var(--amber-bg);color:var(--amber)",
    timeout: "background:var(--red-bg);color:var(--red)",
    failure: "background:var(--red-bg);color:var(--red)"
  };
  function fmtEventTime(iso) {
    return fmtClock(iso);
  }
  var REASON_MAX = 120;
  function eventTicket(e) {
    if (e && e.issue != null && e.issue !== "")
      return Number(e.issue);
    const m = /^\s*#(\d+)\b/.exec(e && e.message || "");
    return m ? Number(m[1]) : null;
  }
  function eventRaw(e) {
    return String(e && (e.raw != null ? e.raw : e.message) || "").trim();
  }
  function eventReason(e) {
    const type = EVENT_LABEL[e.type] ? e.type : "failure";
    let r = e.summary ? String(e.summary) : type === "dispatched" ? e.dispatcher || "unknown" : eventRaw(e);
    r = (r.split(/\r?\n/).find((l) => l.trim()) || "").trim();
    if (!e.summary)
      r = r.replace(/^#\d+\s*/, "");
    return r.length > REASON_MAX ? r.slice(0, REASON_MAX - 1) + "\u2026" : r;
  }
  function eventKey(e) {
    return `${e.type}|${e.at}|${e.message || ""}|${e.dispatcher || ""}`;
  }
  var _open = /* @__PURE__ */ new Set();
  function eventRowHtml(e, isOpen = _open.has(eventKey(e))) {
    const type = EVENT_LABEL[e.type] ? e.type : "failure";
    const tk = eventTicket(e);
    const raw = eventRaw(e);
    const key = _esc10(eventKey(e));
    const btn = raw ? `<button type="button" class="btn sm run-ev-toggle" aria-expanded="${isOpen}" data-ev-key="${key}" style="margin-left:auto;flex:none">details</button>` : "";
    const panel = raw && isOpen ? `<pre class="run-ev-raw mono" style="margin:0;padding:6px 16px 8px 16px;white-space:pre-wrap;font-size:12px;color:var(--text-sub)">${_esc10(raw)}</pre>` : "";
    const sep = `<span style="color:var(--text-sub)">\xB7</span>`;
    const time = fmtEventTime(e.at);
    const timeHtml = time ? `<span class="mono run-ev-time" style="color:var(--text-sub);flex:none">${_esc10(time)}</span>${sep}` : "";
    const open = `<div class="run-ev-item" data-event-type="${_esc10(type)}"><div class="row run-ev-row" style="display:flex;align-items:center;gap:8px;padding:6px 16px;white-space:nowrap;overflow:hidden">`;
    if (type === "dispatched") {
      return open + timeHtml + `<span class="run-ev-detail" style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--text)">${_esc10(EVENT_LABEL[type])} ${_esc10(eventReason(e))}</span>${btn}</div>${panel}</div>`;
    }
    return open + timeHtml + `<span class="st run-ev-type" style="flex:none;${EVENT_STYLE[type]}">${_esc10(EVENT_LABEL[type])}</span>${sep}` + (tk != null ? `<span class="mono run-ev-ticket" style="flex:none">#${_esc10(tk)}</span>${sep}` : "") + `<span class="run-ev-detail" style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${_esc10(eventReason(e))}</span>${btn}</div>${panel}</div>`;
  }
  function eventsHtml(events) {
    const list = events && events.length ? events.map((e) => eventRowHtml(e)).join("") : `<div class="row run-ev-empty" style="padding:12px 16px;color:var(--text-sub)">No events yet</div>`;
    return `<section class="card" data-ref="run.events" style="margin-bottom:12px;background:var(--surface);border:1px solid var(--border);border-radius:10px"><div style="padding:12px 16px"><b>Events</b></div>${list}</section>`;
  }
  function logTailShellHtml(target) {
    return `<section class="card" data-ref="run.log-tail" style="margin-bottom:12px;background:var(--surface);border:1px solid var(--border);border-radius:10px"><div style="display:flex;align-items:center;gap:8px;padding:12px 16px"><b>Now</b><span class="mono" style="color:var(--text-sub);font-size:12px">#${_esc10(target.issue)} \xB7 ${_esc10(target.agent)}</span><span class="run-log-toggle" style="margin-left:auto">${feedToggleHtml(isRaw())}</span><a class="btn sm run-log-full" href="${_esc10(fullLogUrl(target))}" data-lv-open="${_esc10(target.issue)}" data-lv-run="${_esc10(target.runId)}" data-lv-step="${_esc10(target.agent)}">Full log</a></div><pre class="run-log-body mono" style="margin:0;height:260px;overflow:auto;padding:12px 16px;background:var(--surface-2);color:var(--text);font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;white-space:pre-wrap;border-radius:0 0 10px 10px"></pre></section>`;
  }
  var _lastLog = null;
  function applyLogText(body, text) {
    const was = isAtBottom(body);
    _lastLog = text;
    if (isRaw() || !hasStreamJson(text))
      body.textContent = text;
    else
      body.innerHTML = feedBodyHtml(text, false);
    const top = nextScrollTop(was, body.scrollHeight);
    if (top !== null)
      body.scrollTop = top;
  }
  function fmtLastRun(iso, now = Date.now()) {
    return fmtDate(iso, now);
  }
  var _CHIP = {
    failed: "background:#FEE2E2;color:#991B1B",
    done: "background:#DCFCE7;color:#166534",
    complete: "background:#DCFCE7;color:#166534",
    completed: "background:#DCFCE7;color:#166534",
    running: "background:#DBEAFE;color:#1E40AF",
    paused: "background:#FEF3C7;color:#92400E"
  };
  function prettySprint(label) {
    const m = /^sprint[-\s]*(\d+(?:\.\d+)*)$/i.exec(String(label || "").trim());
    return m ? `Sprint ${m[1]}` : String(label || "");
  }
  function dedupeRole(reason) {
    return String(reason || "").replace(/^\s*(\w+)(?:\s*:)?\s+\1\b/i, "$1");
  }
  function idleHtml(idle, now = Date.now()) {
    const last = idle && idle.last_run;
    const next = idle && idle.next_sprint;
    let lastHtml = "";
    if (last) {
      const when = fmtLastRun(last.finished_at, now);
      lastHtml = `<div data-ref="run.idle.last">Last run <span class="chip" data-status="${_esc10(last.status)}" style="${_CHIP[String(last.status).toLowerCase()] || ""}">${_esc10(last.status)}</span> <span class="mono">${_esc10(prettySprint(last.sprint_label))}</span> ` + (last.reason ? `<span data-ref="run.idle.reason">: ${_esc10(dedupeRole(last.reason))}</span> ` : "") + `<span style="color:var(--text-sub)">${when ? `finished ${_esc10(when)}` : "not finished"}</span> <a href="#" class="run-idle-history" data-ref="run.idle.history-link" data-label="${_esc10(last.sprint_label || "")}">View in History</a></div>`;
    }
    const num2 = next ? String(next.label || "").match(/(\d+)\s*$/) : null;
    const runText = next ? `\u25B6 Run Sprint ${num2 ? num2[1] : _esc10(next.label)}` : "";
    const actions = `<div class="run-idle-actions" data-ref="run.idle.actions" style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn sm run-idle-plan" type="button" data-ref="run.idle.plan">Go to Plan</button>` + (next ? `<button class="btn sm pri run-idle-run" type="button" data-ref="run.idle.next" data-label="${_esc10(next.label)}">${runText}</button>` : "") + `</div>`;
    return `<section class="card" data-ref="run.idle" style="padding:16px;display:grid;gap:10px;background:var(--surface);border:1px solid var(--border);border-radius:10px"><p class="smgmt-running-empty-title" data-ref="run.idle.empty" style="margin:0">No sprint is running</p>${lastHtml}${actions}</section>`;
  }
  var _s4 = { run: null, runId: null, target: null, key: "", timer: null, events: null, evSig: "" };
  var _el = (id) => typeof document !== "undefined" ? document.getElementById(id) : null;
  function _stopPolling() {
    if (_s4.timer) {
      clearInterval(_s4.timer);
      _s4.timer = null;
    }
  }
  async function pollTail(f = globalThis.fetch) {
    const t = _s4.target;
    const mount2 = _el("run-log-mount");
    const body = mount2 && mount2.querySelector(".run-log-body");
    if (!t || !body)
      return;
    const key = _s4.key;
    let msg = "";
    try {
      const r = await f(tailUrl(t));
      if (key !== _s4.key)
        return;
      if (!r.ok)
        msg = `Log unavailable (HTTP ${r.status})`;
      else {
        const text = await r.text();
        if (!text)
          msg = "No log output yet";
        else {
          applyLogText(body, text);
          return;
        }
      }
    } catch (_) {
      if (key !== _s4.key)
        return;
      msg = "Log unavailable";
    }
    body.textContent = msg;
  }
  async function _refreshEvents(runId, f) {
    try {
      const r = await f(`/api/sprints/dispatch/${encodeURIComponent(runId)}/events`);
      if (r.ok)
        _s4.events = (await r.json()).events || [];
    } catch (_) {
    }
    const m = _el("run-events-mount");
    if (!m)
      return;
    const sig = JSON.stringify(_s4.events);
    if (sig !== _s4.evSig || !m.firstChild) {
      _s4.evSig = sig;
      m.innerHTML = eventsHtml(_s4.events);
    }
  }
  async function runLogEventsUpdate(live, f = globalThis.fetch) {
    const runId = live && live.dispatch && live.dispatch.run_id;
    const logM = _el("run-log-mount");
    const evM = _el("run-events-mount");
    if (!runId) {
      _s4.run = null;
      _s4.runId = null;
      _s4.target = null;
      _s4.key = "";
      _s4.events = null;
      _s4.evSig = "";
      _stopPolling();
      if (logM)
        logM.innerHTML = "";
      if (evM)
        evM.innerHTML = "";
      return;
    }
    if (_s4.runId !== runId) {
      _s4.runId = runId;
      _s4.events = null;
      _s4.evSig = "";
    }
    try {
      const cs = globalThis.commanderStatus;
      if (cs && cs.dispatchRunCached)
        _s4.run = await cs.dispatchRunCached(runId) || _s4.run;
      else {
        const r = await f(`/api/sprints/dispatch/${encodeURIComponent(runId)}`);
        if (r.ok)
          _s4.run = await r.json();
      }
    } catch (_) {
    }
    await _refreshEvents(runId, f);
    const target = logTarget(_s4.run);
    if (target && !target.runId)
      target.runId = runId;
    const key = target ? `${target.runId}/${target.sprint}/${target.issue}/${target.agent}` : "";
    if (!target) {
      _s4.target = null;
      _s4.key = "";
      _stopPolling();
      if (logM)
        logM.innerHTML = "";
      return;
    }
    if (key !== _s4.key || !(logM && logM.firstChild)) {
      _s4.target = target;
      _s4.key = key;
      target.project = _s4.run && _s4.run.repo || "";
      if (logM)
        logM.innerHTML = logTailShellHtml(target);
      pollTail(f);
    }
    if (!_s4.timer)
      _s4.timer = setInterval(() => pollTail(), POLL_MS);
  }
  function runLogEventsStop() {
    _s4.key = "";
    _s4.target = null;
    _stopPolling();
  }
  var _idleSig = "";
  async function runIdleUpdate(project, f = globalThis.fetch) {
    runLogEventsStop();
    const m = _el("run-idle-mount");
    if (!m || !project)
      return;
    if (!m.firstChild)
      m.innerHTML = runIdleSkeletonHtml();
    let idle = null;
    try {
      const r = await f(`/api/run/idle?project=${encodeURIComponent(project)}`);
      if (r.ok)
        idle = await r.json();
    } catch (_) {
    }
    const last = idle && idle.last_run;
    if (idle && (idle.running || last && last.status === "running")) {
      m.innerHTML = "";
      _idleSig = "";
      const label = idle.sprint_label || last && last.sprint_label;
      if (label && typeof globalThis._smgmtAdoptRunning === "function")
        globalThis._smgmtAdoptRunning(label);
      return;
    }
    const sig = JSON.stringify(idle);
    if (sig !== _idleSig || !m.firstChild || m.querySelector(".run-skeleton")) {
      _idleSig = sig;
      m.innerHTML = idleHtml(idle);
    }
  }
  function runLogEventsInit(doc = globalThis.document) {
    if (!doc || doc.__runLogEventsInit)
      return;
    doc.__runLogEventsInit = true;
    feedInit(doc, () => {
      const body = _el("run-log-mount") && _el("run-log-mount").querySelector(".run-log-body");
      const btn = _el("run-log-mount") && _el("run-log-mount").querySelector(".run-log-toggle");
      if (btn)
        btn.innerHTML = feedToggleHtml(isRaw());
      if (body && _lastLog != null)
        applyLogText(body, _lastLog);
      if (typeof globalThis.__fdRepaint === "function")
        globalThis.__fdRepaint();
    });
    doc.addEventListener("click", (e) => {
      const t = e.target.closest && e.target.closest(".run-ev-toggle");
      if (t) {
        const k = t.dataset.evKey;
        if (_open.has(k))
          _open.delete(k);
        else
          _open.add(k);
        const m = _el("run-events-mount");
        if (m) {
          m.innerHTML = eventsHtml(_s4.events);
          _s4.evSig = JSON.stringify(_s4.events);
          const again = [...m.querySelectorAll(".run-ev-toggle")].find((b2) => b2.dataset.evKey === k);
          if (again)
            again.focus();
        }
        return;
      }
      const h = e.target.closest && e.target.closest('[data-ref="run.idle"] .run-idle-history');
      if (h) {
        e.preventDefault();
        if (typeof globalThis.projNavTop === "function")
          globalThis.projNavTop("history");
        return;
      }
      if (e.target.closest && e.target.closest('[data-ref="run.idle"] .run-idle-plan')) {
        if (typeof globalThis.projNavTop === "function")
          globalThis.projNavTop("plan");
        return;
      }
      const b = e.target.closest && e.target.closest('[data-ref="run.idle"] .run-idle-run');
      if (b && !b.disabled && typeof globalThis.smgmtRunSprint === "function") {
        globalThis.smgmtRunSprint(b.dataset.label);
      }
    });
    doc.addEventListener("visibilitychange", () => {
      if (doc.hidden)
        runLogEventsStop();
    });
  }

  // apps/dashboard/static/src/run/log-viewer.js
  var _esc11 = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  var POLL_MS2 = 3e3;
  var lvState = { open: false, issue: null, step: "", runId: "", text: "", follow: true, key: 0 };
  var _timer2 = null;
  var _doc2 = null;
  var _fetch2 = null;
  var _seg2 = (v) => encodeURIComponent(String(v));
  function viewerLogUrl({ runId, issue, step }) {
    return `/api/sprints/dispatch/${_seg2(runId)}/log?issue=${_seg2(issue)}&step=${_seg2(step)}&tail=100000`;
  }
  function followAfterScroll(el) {
    return isAtBottom(el);
  }
  function viewerHtml(st, raw = isRaw()) {
    return `<div class="lv-overlay" data-ref="run.log-viewer" role="dialog" aria-label="Full log" style="position:fixed;inset:0;z-index:var(--z-sticky-top,100);display:flex;flex-direction:column;background:var(--surface,#fff)"><div class="lv-bar" style="display:flex;align-items:center;gap:8px;padding:10px 16px;border-bottom:1px solid var(--border,#e4e4e7)"><b>Full log</b><span class="mono" style="color:var(--text-sub);font-size:12px">#${_esc11(st.issue)} \xB7 ${_esc11(st.step)}</span><span style="margin-left:auto;display:flex;gap:6px;align-items:center"><span class="lv-toggle">${feedToggleHtml(raw)}</span><button type="button" class="btn sm lv-follow" aria-pressed="${st.follow}">Follow tail${st.follow ? ": on" : ": off"}</button><button type="button" class="btn sm lv-copy">Copy</button><button type="button" class="btn sm lv-close" aria-label="Close">Close</button></span></div><pre class="lv-body mono" style="flex:1;margin:0;overflow:auto;padding:12px 16px;white-space:pre-wrap;font-size:12px;background:var(--surface-2,#18181b);color:var(--text)"></pre></div>`;
  }
  function _root2() {
    let r = _doc2.getElementById("lv-root");
    if (!r) {
      r = _doc2.createElement("div");
      r.id = "lv-root";
      _doc2.body.appendChild(r);
    }
    return r;
  }
  function _paintBody() {
    const body = _doc2 && _doc2.querySelector("#lv-root .lv-body");
    if (!body)
      return;
    const t = lvState.text;
    if (isRaw() || !hasStreamJson(t))
      body.textContent = t;
    else
      body.innerHTML = feedBodyHtml(t, false);
    if (lvState.follow)
      body.scrollTop = body.scrollHeight;
  }
  function _paintChrome() {
    const r = _doc2.getElementById("lv-root");
    if (!r)
      return;
    const f = r.querySelector(".lv-follow");
    if (f) {
      f.setAttribute("aria-pressed", String(lvState.follow));
      f.textContent = `Follow tail${lvState.follow ? ": on" : ": off"}`;
    }
    const tg = r.querySelector(".lv-toggle");
    if (tg)
      tg.innerHTML = feedToggleHtml(isRaw());
  }
  async function lvFetch() {
    if (!lvState.open || !_fetch2)
      return;
    const key = lvState.key;
    try {
      const r = await _fetch2(viewerLogUrl(lvState));
      if (key !== lvState.key || !lvState.open)
        return;
      lvState.text = r.ok ? await r.text() : `Log unavailable (HTTP ${r.status})`;
    } catch (_) {
      if (key !== lvState.key)
        return;
      lvState.text = "Log unavailable";
    }
    _paintBody();
  }
  function openLogViewer({ runId, issue, step }, doc = globalThis.document, f = globalThis.fetch) {
    _doc2 = doc;
    _fetch2 = f ? f.bind(globalThis) : null;
    Object.assign(lvState, { open: true, issue, step, runId, text: "", follow: true, key: lvState.key + 1 });
    _root2().innerHTML = viewerHtml(lvState);
    if (_timer2)
      clearInterval(_timer2);
    _timer2 = setInterval(lvFetch, POLL_MS2);
    return lvFetch();
  }
  function closeLogViewer() {
    lvState.open = false;
    lvState.key += 1;
    if (_timer2) {
      clearInterval(_timer2);
      _timer2 = null;
    }
    const r = _doc2 && _doc2.getElementById("lv-root");
    if (r)
      r.innerHTML = "";
  }
  function copyLog(nav = globalThis.navigator) {
    return nav && nav.clipboard ? nav.clipboard.writeText(lvState.text) : Promise.resolve();
  }
  function handleViewerClick(e, doc = globalThis.document, f = globalThis.fetch) {
    const t = e.target && e.target.closest ? e.target : null;
    if (!t)
      return false;
    const open = t.closest("[data-lv-open]");
    if (open) {
      if (e.preventDefault)
        e.preventDefault();
      openLogViewer({ runId: open.dataset.lvRun, issue: open.dataset.lvOpen, step: open.dataset.lvStep }, doc, f);
      return true;
    }
    if (!lvState.open)
      return false;
    if (t.closest(".lv-close")) {
      closeLogViewer();
      return true;
    }
    if (t.closest(".lv-copy")) {
      copyLog();
      return true;
    }
    if (t.closest(".lv-follow")) {
      lvState.follow = !lvState.follow;
      _paintChrome();
      _paintBody();
      return true;
    }
    return false;
  }
  function logViewerInit(doc = globalThis.document, f = globalThis.fetch) {
    if (!doc || doc.__logViewerInit)
      return;
    doc.__logViewerInit = true;
    doc.addEventListener("click", (e) => {
      handleViewerClick(e, doc, f);
    });
    doc.addEventListener("scroll", (e) => {
      const el = e.target;
      if (lvState.open && el && el.classList && el.classList.contains("lv-body")) {
        const on = followAfterScroll(el);
        if (on !== lvState.follow) {
          lvState.follow = on;
          _doc2 = doc;
          _paintChrome();
        }
      }
    }, true);
    doc.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && lvState.open)
        closeLogViewer();
    });
    feedInit(doc, () => {
      _doc2 = doc;
      _paintChrome();
      _paintBody();
    });
  }

  // apps/dashboard/static/src/reasoning.js
  async function fetchRunReasoning(runId) {
    const resp = await fetch("/api/runs/" + encodeURIComponent(runId) + "/reasoning");
    if (!resp.ok)
      throw new Error("HTTP " + resp.status);
    return resp.json();
  }

  // apps/dashboard/static/src/home/live-refresh.js
  var REPORT_REFRESH_INTERVAL_MS = 2e4;
  function startDevReportAutoRefresh({
    fetchFn,
    interval = REPORT_REFRESH_INTERVAL_MS,
    onUpdate
  } = {}) {
    const tick = async () => {
      try {
        await fetchFn();
        if (typeof onUpdate === "function") {
          onUpdate((/* @__PURE__ */ new Date()).toISOString());
        }
      } catch (_) {
      }
    };
    const handle = visibilityInterval(tick, interval);
    return () => clearInterval(handle);
  }

  // apps/dashboard/static/src/toast/toast.js
  var ICONS = {
    success: "ti-circle-check",
    error: "ti-circle-x",
    info: "ti-info-circle",
    warning: "ti-alert-triangle"
  };
  var VALID_KINDS = ["success", "error", "info", "warning"];
  var MAX_TOASTS = 5;
  var AUTO_DISMISS_MS = 4e3;
  function escapeHtml(str) {
    var d = document.createElement("div");
    d.textContent = str;
    return d.innerHTML;
  }
  function removeToast(toast) {
    if (!toast.isConnected)
      return;
    toast.classList.add("toast-removing");
    toast.addEventListener("animationend", function() {
      if (toast.parentNode)
        toast.parentNode.removeChild(toast);
    }, { once: true });
  }
  function showToast(message, kind, action, opts) {
    var dismissMs = opts && opts.duration || AUTO_DISMISS_MS;
    if (VALID_KINDS.indexOf(kind) === -1)
      kind = "info";
    var container = document.getElementById("toast-container");
    var existing = container.querySelectorAll(".toast:not(.toast-removing)");
    if (existing.length >= MAX_TOASTS) {
      removeToast(existing[0]);
    }
    var toast = document.createElement("div");
    toast.className = "toast toast-" + kind;
    toast.setAttribute("role", "alert");
    var iconEl = document.createElement("i");
    iconEl.className = "ti " + ICONS[kind] + " toast-icon";
    iconEl.setAttribute("aria-hidden", "true");
    var bodyEl = document.createElement("div");
    bodyEl.className = "toast-body";
    var msgEl = document.createElement("div");
    msgEl.className = "toast-message";
    msgEl.innerHTML = escapeHtml(message);
    bodyEl.appendChild(msgEl);
    if (action && action.label && typeof action.handler === "function") {
      var actionBtn = document.createElement("button");
      actionBtn.className = "toast-action";
      actionBtn.type = "button";
      actionBtn.textContent = action.label;
      actionBtn.addEventListener("click", function() {
        removeToast(toast);
        action.handler();
      });
      bodyEl.appendChild(actionBtn);
    }
    var dismissBtn = document.createElement("button");
    dismissBtn.className = "toast-dismiss";
    dismissBtn.type = "button";
    dismissBtn.setAttribute("aria-label", "Dismiss");
    dismissBtn.textContent = "\xD7";
    dismissBtn.addEventListener("click", function() {
      removeToast(toast);
    });
    toast.appendChild(iconEl);
    toast.appendChild(bodyEl);
    toast.appendChild(dismissBtn);
    var timerId = setTimeout(function() {
      removeToast(toast);
    }, dismissMs);
    toast.addEventListener("mouseenter", function() {
      clearTimeout(timerId);
    });
    toast.addEventListener("mouseleave", function() {
      timerId = setTimeout(function() {
        removeToast(toast);
      }, dismissMs);
    });
    container.appendChild(toast);
  }

  // apps/dashboard/static/src/settings/folder-browser.js
  var folder_browser_exports = {};
  __export(folder_browser_exports, {
    _envEnterFolder: () => _envEnterFolder,
    _fetchBrowserList: () => _fetchBrowserList,
    _getBrowserState: () => _getBrowserState,
    _renderBrowserList: () => _renderBrowserList,
    chooseFolder: () => chooseFolder,
    closeBrowser: () => closeBrowser,
    goUp: () => goUp,
    openBrowser: () => openBrowser
  });
  var _envBrowserTargetInput = null;
  var _envBrowserCurrentPath = "";
  function _getBrowserState() {
    return { target: _envBrowserTargetInput, path: _envBrowserCurrentPath };
  }
  function openBrowser(inputId) {
    _envBrowserTargetInput = inputId;
    const inp = document.getElementById(inputId);
    _envBrowserCurrentPath = inp ? inp.value || "~" : "~";
    document.getElementById("envBrowserTitle").textContent = "Select folder for " + inputId.replace("ps-env-path-", "");
    document.getElementById("envBrowserModal").classList.add("open");
    _fetchBrowserList(_envBrowserCurrentPath);
  }
  function closeBrowser() {
    document.getElementById("envBrowserModal").classList.remove("open");
    _envBrowserTargetInput = null;
  }
  function chooseFolder() {
    if (_envBrowserTargetInput) {
      const inp = document.getElementById(_envBrowserTargetInput);
      if (inp)
        inp.value = _envBrowserCurrentPath;
    }
    closeBrowser();
  }
  function goUp() {
    if (!_envBrowserCurrentPath || _envBrowserCurrentPath === "~")
      return;
    const parts = _envBrowserCurrentPath.split("/");
    parts.pop();
    const parent = parts.join("/") || "/";
    _envBrowserCurrentPath = parent;
    return _fetchBrowserList(parent);
  }
  function _envEnterFolder(path) {
    _envBrowserCurrentPath = path;
    return _fetchBrowserList(path);
  }
  function _fetchBrowserList(path) {
    const list = document.getElementById("envBrowserList");
    list.innerHTML = '<div class="ps-fs-row" style="cursor:default;color:var(--text-sub)"><i class="ti ti-loader-2"></i><span class="ps-fs-name">Loading\u2026</span></div>';
    return fetch("/api/fs/list?path=" + encodeURIComponent(path)).then((r) => r.json()).then((data) => {
      _envBrowserCurrentPath = data.current || path;
      _renderBrowserList(data.entries || [], data.current || path);
    }).catch(() => {
    });
  }
  function _renderBrowserList(entries, currentPath) {
    const list = document.getElementById("envBrowserList");
    const pathBar = document.getElementById("envBrowserPath");
    const selected = document.getElementById("envBrowserSelected");
    pathBar.textContent = currentPath || "~";
    selected.textContent = currentPath || "~";
    let html = "";
    if (currentPath && currentPath !== "~") {
      html += '<div class="ps-fs-row up" onclick="goUp()"><i class="ti ti-corner-left-up"></i><span class="ps-fs-name">..</span></div>';
    }
    if (!entries || entries.length === 0) {
      html += '<div class="ps-fs-row" style="cursor:default;color:var(--text-sub)"><i class="ti ti-folder-off"></i><span class="ps-fs-name">No subfolders</span></div>';
    }
    entries.forEach(function(e) {
      const escapedPath = e.path.replace(/'/g, "\\'");
      html += `<div class="ps-fs-row folder" onclick="_envEnterFolder('` + escapedPath + `')"><i class="ti ti-folder"></i><span class="ps-fs-name">` + e.name + '</span><span class="enter">\u203A</span></div>';
    });
    list.innerHTML = html;
  }

  // apps/dashboard/static/src/issues/row-actions.js
  var UNDO_TOAST_MS = 8e3;
  function toggleRowMenu(btn) {
    const menu = btn.nextElementSibling;
    if (!menu)
      return;
    const open = menu.hidden;
    document.querySelectorAll(".ticket-row-menu").forEach((m) => {
      m.hidden = true;
    });
    menu.hidden = !open;
    btn.setAttribute("aria-expanded", String(open));
  }
  async function _post4(fetchFn, action, num2, repo) {
    const res = await fetchFn(
      `/api/issues/${num2}/${action}?repo=${encodeURIComponent(repo)}`,
      { method: "POST" }
    );
    if (!res.ok)
      throw new Error(`HTTP ${res.status}`);
  }
  async function closeIssueWithUndo({ num: num2, repo, fetchFn, showToast: showToast2, onClosed, onRestored }) {
    try {
      await _post4(fetchFn, "close", num2, repo);
    } catch (e) {
      showToast2(`Failed to close #${num2}: ${e.message}`, "error");
      return false;
    }
    if (onClosed)
      onClosed(num2);
    showToast2(`Closed #${num2}`, "success", {
      label: "Undo",
      handler: async () => {
        try {
          await _post4(fetchFn, "reopen", num2, repo);
          if (onRestored)
            onRestored(num2);
        } catch (e) {
          showToast2(`Failed to restore #${num2}: ${e.message}`, "error");
        }
      }
    }, { duration: UNDO_TOAST_MS });
    return true;
  }

  // apps/dashboard/static/src/bulk-create/sse-watchdog.js
  var BC_SSE_FIRST_FRAME_MS = 2e4;
  var BC_SSE_IDLE_MS = 12e4;
  function createSseWatchdog(ms, onTimeout, timers = globalThis) {
    let handle = null;
    let stopped = false;
    const arm = (delay) => {
      if (handle !== null)
        timers.clearTimeout(handle);
      handle = timers.setTimeout(() => {
        handle = null;
        if (!stopped)
          onTimeout();
      }, delay);
    };
    arm(ms);
    return {
      touch(nextMs = ms) {
        if (!stopped)
          arm(nextMs);
      },
      stop() {
        stopped = true;
        if (handle !== null)
          timers.clearTimeout(handle);
        handle = null;
      }
    };
  }
  var BC_SSE_TIMEOUT_MESSAGE = "Lost connection to the bulk-create stream (no response from the server). The job may still be running.";
  function wireBulkStreamWatchdog(es, ctx, timers = globalThis, doc = globalThis.document) {
    const wd = createSseWatchdog(BC_SSE_FIRST_FRAME_MS, () => {
      if (!ctx.isCurrent(es))
        return;
      es.close();
      ctx.clearCurrent();
      showSseTimeoutError(ctx.getHost(), ctx.retry, doc);
    }, timers);
    const touch = () => {
      const st = ctx.getJobState();
      const running = !st || st.status === "running" || ctx.isPosting();
      if (running)
        wd.touch(BC_SSE_IDLE_MS);
      else
        wd.stop();
    };
    es.addEventListener("snapshot", touch);
    es.addEventListener("update", touch);
    return wd;
  }
  function showSseTimeoutError(host, onRetry, doc = globalThis.document) {
    if (!host)
      return null;
    host.innerHTML = "";
    host.classList.remove("hidden");
    host.setAttribute("role", "alert");
    const msg = doc.createElement("span");
    msg.textContent = BC_SSE_TIMEOUT_MESSAGE + " ";
    const btn = doc.createElement("button");
    btn.type = "button";
    btn.textContent = "Retry";
    btn.className = "bc-bulk-btn";
    btn.addEventListener("click", () => {
      host.classList.add("hidden");
      onRetry();
    });
    host.appendChild(msg);
    host.appendChild(btn);
    return btn;
  }

  // apps/dashboard/static/src/bulk-create/sse-connect.js
  function connectBulkSse(jobId, ctx, EventSourceCtor = globalThis.EventSource) {
    const prev = ctx.getEventSource();
    if (prev)
      prev.close();
    ctx.setEventSource(null);
    const es = new EventSourceCtor(`/api/tickets/bulk/${jobId}/stream`);
    ctx.setEventSource(es);
    ctx.wireWatchdog(es, () => connectBulkSse(jobId, ctx, EventSourceCtor));
    es.addEventListener("snapshot", (e) => {
      try {
        ctx.setJobState(JSON.parse(e.data));
        ctx.renderStep2();
        ctx.updateBadge();
      } catch (_) {
      }
    });
    es.addEventListener("update", (e) => {
      try {
        const event = JSON.parse(e.data);
        const state = ctx.getJobState();
        if (event.type === "ticket_update" && state) {
          state.tickets[event.ticket.index] = event.ticket;
          ctx.renderStep2();
          ctx.updateBadge();
        } else if (event.type === "job_drafts_ready" && state) {
          state.status = "drafts_ready";
          ctx.renderStep2();
          ctx.updateBadge();
        } else if (event.type === "job_done" && state) {
          state.status = "done";
          ctx.stopPostPoll();
          es.close();
          ctx.setEventSource(null);
          if (ctx.isPosting()) {
            ctx.setPostingComplete(true);
          } else {
            ctx.clearJobId();
          }
          ctx.renderStep2();
          ctx.updateBadge();
        }
      } catch (_) {
      }
    });
    es.onerror = () => {
      if (es.readyState === 2) {
        const st = ctx.getJobState();
        const staleRunning = st && st.status === "running";
        if (!st || staleRunning) {
          es.close();
          if (ctx.getEventSource() === es)
            ctx.setEventSource(null);
          ctx.recoverFromStaleJob();
        }
      }
    };
    return es;
  }

  // apps/dashboard/static/src/overview/needs-attention.js
  var needs_attention_exports = {};
  __export(needs_attention_exports, {
    KIND_LABEL: () => KIND_LABEL,
    KIND_ORDER: () => KIND_ORDER,
    TYPE_LABEL: () => TYPE_LABEL,
    ageText: () => ageText,
    attentionSection: () => attentionSection,
    autopilotChipText: () => autopilotChipText,
    draftText: () => draftText,
    esc: () => esc5,
    groupRows: () => groupRows2,
    lastRunLine: () => lastRunLine,
    lineText: () => lineText,
    listHtml: () => listHtml,
    loadAttention: () => loadAttention,
    loadAutopilotChip: () => loadAutopilotChip,
    loadUsage: () => loadUsage,
    metaText: () => metaText,
    mount: () => mount,
    orderRows: () => orderRows,
    renderAttention: () => renderAttention,
    rowHref: () => rowHref,
    rowHtml: () => rowHtml3,
    rowType: () => rowType,
    skippedHtml: () => skippedHtml,
    slotsChipHtml: () => slotsChipHtml,
    snapshotRows: () => snapshotRows,
    summaryText: () => summaryText2
  });

  // apps/dashboard/static/src/shared/project-color.js
  var HEX = /^#[0-9a-fA-F]{6}$/;
  var FALLBACK = "#6B7280";
  function safeColor(c) {
    return HEX.test(String(c || "")) ? String(c).toUpperCase() : FALLBACK;
  }
  function lum(hex) {
    const ch = [1, 3, 5].map((i) => {
      const v = parseInt(hex.slice(i, i + 2), 16) / 255;
      return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
  }
  function contrast(a, b) {
    const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
    return (hi + 0.05) / (lo + 0.05);
  }
  function readableText(bg) {
    const c = safeColor(bg);
    const best = contrast(c, "#111111") >= contrast(c, "#FFFFFF") ? "#111111" : "#FFFFFF";
    return contrast(c, best) >= 4.5 || contrast(c, "#000000") <= contrast(c, best) ? best : "#000000";
  }
  function tagHtml(name, color, esc6) {
    const bg = safeColor(color);
    return '<span class="ov-tag" data-ref="ov.attention.project-tag" data-color="' + bg + '" style="background:' + bg + ";color:" + readableText(bg) + '">' + esc6(name) + "</span>";
  }
  function swatchHtml(color) {
    const bg = safeColor(color);
    return '<span class="ov-sq" data-ref="ov.project-color" data-color="' + bg + '" style="background:' + bg + '"></span>';
  }

  // apps/dashboard/static/src/overview/signoff-all.js
  var TOKEN_KEY4 = "commander_api_token";
  var PROJECT_COLORS = { commander: "#3B82F6", "perf-coach": "#8B5CF6", lookout: "#0D9488", "viral-radar": "#F97316" };
  function esc3(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  }
  var plural = (n, one, many) => n + " " + (n === 1 ? one : many);
  var sprintName = (label) => {
    const m = /^sprint-(\d+)/.exec(label || "");
    return m ? "Sprint " + m[1] : label || "";
  };
  function finishedRows(snapshot) {
    const rows = snapshot && snapshot.rows || [];
    const running = new Set((snapshot && snapshot.running_sprints || []).map((r) => r.repo + "|" + r.sprint));
    return rows.filter((r) => r.kind === "uat_waiting" && !running.has(r.repo + "|" + r.sprint));
  }
  function buttonLabel(n) {
    return "Sign off all \xB7 " + plural(n, "sprint", "sprints");
  }
  function runningLine(snapshot, nameOf) {
    const list = snapshot && snapshot.running_sprints || [];
    if (!list.length)
      return "";
    const names = list.map((r) => (nameOf && nameOf(r.repo) || String(r.repo || "").split("/").pop()) + " " + String(r.sprint || "").replace(/^sprint-/, ""));
    return "Not included, still running: " + names.join(", ");
  }
  function totals(items, ticked) {
    let close = 0, left = 0, n = 0;
    items.forEach((it, i) => {
      if (!ticked[i])
        return;
      n += 1;
      close += it.close || 0;
      left += (it.leftover || []).length;
    });
    return { sprints: n, close, leftover: left };
  }
  function headline(t) {
    return "Sign off " + plural(t.sprints, "sprint", "sprints") + "?";
  }
  function submitLabel(t) {
    return t.sprints ? "Sign off " + plural(t.sprints, "sprint", "sprints") : "Sign off";
  }
  function projectChip(it) {
    const slug2 = String(it.repo || "").split("/").pop();
    const color = PROJECT_COLORS[slug2] || "#64748B";
    return '<span class="soa-chip" data-ref="ov.signoff-dialog.project" style="color:' + color + '"><i style="background:' + color + '"></i>' + esc3(it.project || slug2) + "</span>";
  }
  function itemDetail(it) {
    if (it.error)
      return '<span class="soa-err">' + esc3(it.error) + "</span>";
    if (it.loading)
      return '<span class="soa-dim">Loading\u2026</span>';
    const left = (it.leftover || []).map((n) => "#" + n).join(", ");
    return esc3(plural(it.close || 0, "ticket closes", "tickets close")) + (left ? ' <span class="soa-left">' + esc3(left) + " goes to the backlog</span>" : "");
  }
  function dialogHtml(items, ticked, runLine, phase) {
    const t = totals(items, ticked);
    const running = phase === "running";
    const rows = items.map((it, i) => {
      const st = it.status || "";
      let right;
      if (st === "progress")
        right = '<span class="soa-dim" data-ref="ov.signoff-dialog.status" data-state="progress">Signing off\u2026</span>';
      else if (st === "done")
        right = '<span class="soa-ok" data-ref="ov.signoff-dialog.status" data-state="done">Signed off</span>';
      else if (st === "failed" || st === "skipped") {
        right = '<span class="soa-err" data-ref="ov.signoff-dialog.status" data-state="' + st + '">' + esc3(it.reason || "Failed") + "</span>" + (st === "failed" && !running ? ' <button type="button" class="soa-btn" data-act="retry" data-i="' + i + '">Retry</button>' : "");
      } else
        right = itemDetail(it);
      const box = '<input type="checkbox" data-i="' + i + '" aria-label="Include ' + esc3(sprintName(it.sprint)) + '"' + (ticked[i] ? " checked" : "") + (phase ? " disabled" : "") + ">";
      return '<li class="soa-row" data-ref="ov.signoff-dialog.row" data-i="' + i + '">' + box + projectChip(it) + '<b class="soa-name">' + esc3(sprintName(it.sprint)) + '</b><span class="soa-right">' + right + "</span></li>";
    }).join("");
    const sub = phase ? "" : esc3(plural(t.close, "ticket", "tickets")) + " will be closed as approved. Untick any sprint you haven't tested on UAT.";
    const finished = phase === "done";
    return '<div class="soa-scrim" data-act="cancel"></div><section class="soa-dlg" role="dialog" aria-modal="true" aria-label="Sign off sprints" data-ref="ov.signoff-dialog"><h2 class="soa-h">' + (phase ? "Signing off sprints" : esc3(headline(t))) + '</h2><p class="soa-sub">' + sub + '</p><ul class="soa-list">' + rows + "</ul>" + (runLine ? '<p class="soa-run" data-ref="ov.signoff-dialog.running">' + esc3(runLine) + "</p>" : "") + '<div class="soa-foot"><button type="button" class="soa-btn" data-act="cancel">' + (finished ? "Close" : "Cancel") + "</button>" + (finished ? "" : '<button type="button" class="soa-btn soa-pri" data-act="go" data-ref="ov.signoff-dialog.submit"' + (t.sprints && !running ? "" : " disabled") + ">" + esc3(submitLabel(t)) + "</button>") + "</div></section>";
  }
  var CSS4 = ".soa-root{position:fixed;inset:0;z-index:2000;display:flex;align-items:center;justify-content:center;font:14px/1.4 Inter,system-ui,sans-serif}.soa-scrim{position:absolute;inset:0;background:rgba(0,0,0,.45)}.soa-dlg{position:relative;width:min(664px,calc(100vw - 32px));max-height:calc(100vh - 48px);overflow:auto;background:var(--surface,#fff);color:var(--text,#18181b);border-radius:16px;padding:22px;box-shadow:0 20px 60px rgba(0,0,0,.3);box-sizing:border-box}.soa-h{margin:0;font-size:18px}.soa-sub{margin:4px 0 12px;font-size:13px;color:var(--text-sub,#52525b)}.soa-list{list-style:none;margin:0;padding:0;border:1px solid var(--border,#e4e4e7);border-radius:10px}.soa-row{display:flex;align-items:center;gap:12px;padding:10px 12px;border-top:1px solid var(--border,#e4e4e7)}.soa-row:first-child{border-top:0}.soa-chip{display:inline-flex;align-items:center;gap:6px;font-size:11px;font-weight:600;padding:2px 8px;border-radius:10px;background:var(--surface-2,#f4f4f5);white-space:nowrap}.soa-chip i{width:10px;height:10px;border-radius:3px;display:inline-block}.soa-name{white-space:nowrap}.soa-right{margin-left:auto;text-align:right;font-size:13px}.soa-left{color:#92400E;margin-left:8px}.soa-dim{color:var(--text-sub,#52525b)}.soa-ok{color:var(--green,#15803d);font-weight:600}.soa-err{color:var(--red,#b91c1c)}.soa-run{margin:12px 0 0;padding:8px 12px;border-radius:8px;background:var(--surface-2,#f4f4f5);font-size:13px}.soa-foot{display:flex;justify-content:flex-end;gap:8px;margin-top:16px}.soa-btn{font:inherit;font-size:13px;padding:6px 14px;border:1px solid var(--border,#d4d4d8);border-radius:8px;background:var(--surface,#fff);color:var(--text,#18181b);cursor:pointer}.soa-pri{background:var(--text,#18181b);color:var(--bg,#fff);border-color:var(--text,#18181b)}.soa-btn:disabled{opacity:.45;cursor:not-allowed}.soa-all{font:inherit;font-size:13px;font-weight:600;padding:7px 14px;border-radius:8px;border:1px solid var(--text,#18181b);background:var(--text,#18181b);color:var(--bg,#fff);cursor:pointer}";
  function authHeaders(win) {
    const h = { "Content-Type": "application/json" };
    try {
      const t = win.commanderMobileToken && win.commanderMobileToken.getToken && win.commanderMobileToken.getToken() || win.localStorage && win.localStorage.getItem(TOKEN_KEY4) || "";
      if (t)
        h.Authorization = "Bearer " + t;
    } catch (_) {
    }
    return h;
  }
  var enc = encodeURIComponent;
  async function signOffOne(it, deps) {
    const fresh = await deps.snapshot().catch(() => null);
    if (fresh && (fresh.running_sprints || []).some((r2) => r2.repo === it.repo && r2.sprint === it.sprint)) {
      return { ok: false, skipped: true, reason: "Started running after this dialog opened, skipped" };
    }
    let r;
    try {
      r = await deps.fetch("/api/sprints/" + enc(it.sprint) + "/uat-signoff", {
        method: "POST",
        headers: authHeaders(deps.win || globalThis),
        body: JSON.stringify({ project: it.repo })
      });
    } catch (e) {
      return { ok: false, reason: e && e.message || "Request failed" };
    }
    let body = null;
    try {
      body = await r.json();
    } catch (_) {
    }
    if (!r.ok) {
      const d = body && (body.detail || body.error);
      return { ok: false, reason: typeof d === "string" ? d : "HTTP " + r.status };
    }
    if (body && body.errors && body.errors.length) {
      return { ok: false, reason: body.errors.map((e) => (e.number ? "#" + e.number + ": " : "") + e.error).join("; ") };
    }
    return { ok: true };
  }
  async function runBatch(items, indexes, deps, onUpdate) {
    let tokenStop = "";
    for (const i of indexes) {
      const it = items[i];
      if (tokenStop) {
        it.status = "failed";
        it.reason = tokenStop;
        onUpdate(i);
        continue;
      }
      it.status = "progress";
      it.reason = "";
      onUpdate(i);
      const res = await signOffOne(it, deps);
      if (!res.ok && /API token required/i.test(res.reason || ""))
        tokenStop = res.reason;
      it.status = res.ok ? "done" : res.skipped ? "skipped" : "failed";
      it.reason = res.reason || "";
      onUpdate(i);
    }
  }
  function openDialog(snapshot, deps) {
    const doc = deps.doc || document;
    const rows = finishedRows(snapshot);
    const items = rows.map((r) => ({ repo: r.repo, project: r.project, sprint: r.sprint, close: 0, leftover: [], loading: true }));
    const ticked = items.map(() => true);
    const runLine = runningLine(snapshot, (repo) => (rows.find((r) => r.repo === repo) || {}).project);
    if (!doc.getElementById("soa-style")) {
      const s = doc.createElement("style");
      s.id = "soa-style";
      s.textContent = CSS4;
      doc.head.appendChild(s);
    }
    const root2 = doc.createElement("div");
    root2.className = "soa-root";
    doc.body.appendChild(root2);
    let phase = "";
    const render = () => {
      root2.innerHTML = dialogHtml(items, ticked, runLine, phase);
    };
    const close = () => {
      root2.remove();
      if (phase)
        deps.refresh && deps.refresh();
    };
    const ready = Promise.all(items.map(async (it) => {
      try {
        const r = await deps.fetch("/api/sprints/" + enc(it.sprint) + "/uat-preview?project=" + enc(it.repo));
        if (!r.ok)
          throw new Error("HTTP " + r.status);
        const p = await r.json();
        it.close = p.count || 0;
        it.leftover = (p.move_to_backlog || []).map((m) => m.number);
      } catch (e) {
        it.error = "Could not load preview: " + (e && e.message || e);
      }
      it.loading = false;
    })).then(render);
    render();
    async function go(indexes) {
      phase = "running";
      render();
      await runBatch(items, indexes, { fetch: deps.fetch, win: deps.win, snapshot: deps.snapshot }, render);
      phase = "done";
      render();
    }
    root2.addEventListener("change", (ev) => {
      const i = ev.target && ev.target.getAttribute && ev.target.getAttribute("data-i");
      if (i == null || ev.target.type !== "checkbox")
        return;
      ticked[+i] = ev.target.checked;
      render();
    });
    root2.addEventListener("click", (ev) => {
      const el = ev.target.closest && ev.target.closest("[data-act]");
      if (!el || el.disabled)
        return;
      const act = el.getAttribute("data-act");
      if (act === "cancel") {
        if (phase !== "running")
          close();
      } else if (act === "go") {
        go(items.map((_, i) => i).filter((i) => ticked[i] && !items[i].error && !items[i].loading));
      } else if (act === "retry")
        go([+el.getAttribute("data-i")]);
    });
    return { close, items, ticked, ready, root: root2 };
  }
  function renderButton(host, snapshot, onClick) {
    if (!host)
      return;
    const n = finishedRows(snapshot).length;
    if (n < 2) {
      host.innerHTML = "";
      host.hidden = true;
      return;
    }
    host.hidden = false;
    host.innerHTML = '<button type="button" class="soa-all" data-ref="ov.signoff-all">' + esc3(buttonLabel(n)) + "</button>";
    host.querySelector("button").onclick = onClick;
  }

  // apps/dashboard/static/src/shared/loading.js
  var STILL_AFTER_MS = 1e4;
  var TIMEOUT_MS = 45e3;
  function esc4(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  }
  function loadingText(label, elapsedMs, stillAfterMs) {
    const after = stillAfterMs == null ? STILL_AFTER_MS : stillAfterMs;
    if (elapsedMs >= after)
      return "Still loading\u2026 " + Math.floor(elapsedMs / 1e3) + " s";
    return label;
  }
  function spinnerHtml(extraClass) {
    return '<span class="ld-spin' + (extraClass ? " " + extraClass : "") + '" data-ref="loading.spinner" role="presentation"></span>';
  }
  function statusHtml(text) {
    return spinnerHtml() + '<span class="ld-text" data-ref="loading.text">' + esc4(text) + "</span>";
  }
  function shimmerBlock(width, extra) {
    return '<span class="ld-shimmer" data-ref="loading.shimmer" style="width:' + esc4(width) + ";" + (extra || "") + '"></span>';
  }
  function shimmerListHtml(n) {
    const widths = ["300px", "260px", "320px", "240px"];
    let h = '<ul class="ov-list ld-skel-list" aria-hidden="true">';
    for (let i = 0; i < n; i++) {
      h += '<li class="ov-row ld-skel-row">' + shimmerBlock("74px", "height:20px;border-radius:10px") + shimmerBlock("112px", "height:20px;border-radius:10px") + '<span style="flex:1;min-width:0">' + shimmerBlock(widths[i % widths.length], "height:10px;max-width:100%") + "</span>" + shimmerBlock("82px", "height:26px;border-radius:6px") + shimmerBlock("64px", "height:26px;border-radius:6px") + "</li>";
    }
    return h + "</ul>";
  }
  function shimmerTableHtml(columns, widths, rows) {
    let h = '<table class="ovt ld-skel-table" aria-hidden="true"><thead><tr>' + columns.map((c) => "<th>" + esc4(c) + "</th>").join("") + "</tr></thead><tbody>";
    for (let i = 0; i < rows; i++) {
      h += "<tr>" + columns.map((_, j) => "<td>" + shimmerBlock(widths[j % widths.length] || "70%", "height:10px") + "</td>").join("") + "</tr>";
    }
    return h + "</tbody></table>";
  }
  function errorHtml(label, reason) {
    return '<div class="ld-error" role="alert" data-ref="loading.error"><span>Could not load ' + esc4(label) + ": " + esc4(reason) + '</span> <button type="button" class="ld-retry" data-ref="loading.retry">Retry</button></div>';
  }
  var _bars = /* @__PURE__ */ new WeakMap();
  function loadingBar(doc) {
    const d = doc || globalThis.document;
    if (!d)
      return { begin() {
      }, end() {
      }, active: () => 0 };
    if (_bars.has(d))
      return _bars.get(d);
    let n = 0;
    let el = null;
    const ensure = () => {
      if (el && el.isConnected !== false)
        return el;
      el = d.createElement("div");
      el.className = "ld-bar";
      el.setAttribute("data-ref", "loading.bar");
      el.setAttribute("role", "progressbar");
      el.setAttribute("aria-label", "Loading");
      el.hidden = true;
      el.innerHTML = '<div class="ld-bar-fill"></div>';
      (d.body || d.documentElement).insertBefore(el, (d.body || d.documentElement).firstChild);
      return el;
    };
    const bar = {
      begin() {
        n++;
        ensure().hidden = false;
      },
      end() {
        n = Math.max(0, n - 1);
        if (!n && el)
          el.hidden = true;
      },
      active: () => n
    };
    _bars.set(d, bar);
    return bar;
  }
  function setCountPending(el) {
    if (!el)
      return;
    el.innerHTML = spinnerHtml("ld-spin-sm");
    el.setAttribute("aria-busy", "true");
    el.hidden = false;
  }
  function setCount(el, value) {
    if (!el)
      return;
    el.removeAttribute("aria-busy");
    if (value == null || value === "") {
      el.textContent = "";
      el.hidden = true;
      return;
    }
    el.textContent = String(value);
    el.hidden = false;
  }
  function createSection(opts) {
    const { host, statusEl, label, noun, shimmer } = opts;
    const doc = host && host.ownerDocument;
    const timeoutMs = opts.timeoutMs == null ? TIMEOUT_MS : opts.timeoutMs;
    const stillMs = opts.stillAfterMs == null ? STILL_AFTER_MS : opts.stillAfterMs;
    const bar = opts.bar || loadingBar(doc);
    let last = null;
    let seq = 0;
    let hasData = false;
    function setBusy(on) {
      if (host) {
        if (on)
          host.setAttribute("aria-busy", "true");
        else
          host.removeAttribute("aria-busy");
      }
    }
    function clearStatus() {
      if (statusEl) {
        statusEl.innerHTML = "";
        statusEl.removeAttribute("data-loading");
      }
    }
    async function load(task, render, o) {
      last = { task, render };
      const background = !!(o && o.background) && hasData;
      const my = ++seq;
      let tick = null, tm = null;
      const started = Date.now();
      const ctl = typeof AbortController !== "undefined" ? new AbortController() : null;
      if (!background) {
        setBusy(true);
        bar.begin();
        if (host)
          host.innerHTML = shimmer ? shimmer() : "";
        if (statusEl) {
          statusEl.setAttribute("data-loading", "1");
          statusEl.innerHTML = statusHtml(label);
        }
        tick = setInterval(() => {
          const t = statusEl && statusEl.querySelector && statusEl.querySelector(".ld-text");
          if (t)
            t.textContent = loadingText(label, Date.now() - started, stillMs);
        }, 1e3);
      }
      try {
        const data = await Promise.race([
          Promise.resolve().then(() => task({ signal: ctl && ctl.signal })),
          new Promise((_, rej) => {
            tm = setTimeout(() => {
              if (ctl)
                ctl.abort();
              rej(new Error("Timed out after " + Math.round(timeoutMs / 1e3) + " s"));
            }, timeoutMs);
          })
        ]);
        if (my !== seq)
          return null;
        render(data);
        hasData = true;
        return data;
      } catch (e) {
        if (my !== seq)
          return null;
        if (background)
          return null;
        if (host)
          host.innerHTML = errorHtml(noun || label, e && e.message || String(e));
        const btn = host && host.querySelector && host.querySelector('[data-ref="loading.retry"]');
        if (btn)
          btn.addEventListener("click", () => load(last.task, last.render));
        return null;
      } finally {
        clearTimeout(tm);
        if (tick)
          clearInterval(tick);
        if (!background) {
          clearStatus();
          setBusy(false);
          bar.end();
        }
      }
    }
    return { load, hasData: () => hasData };
  }

  // apps/dashboard/static/src/overview/needs-attention.js
  var KIND_ORDER = ["failed", "ready_to_merge", "uat_waiting", "not_ready"];
  var KIND_LABEL = {
    failed: "Failed",
    ready_to_merge: "Ready to merge",
    uat_waiting: "UAT waiting",
    not_ready: "Not ready"
  };
  function esc5(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  }
  function orderRows(rows) {
    const rank = (k) => {
      const i = KIND_ORDER.indexOf(k);
      return i < 0 ? KIND_ORDER.length : i;
    };
    return (Array.isArray(rows) ? rows : []).slice().sort((a, b) => rank(a.kind) - rank(b.kind) || String(a.project).localeCompare(String(b.project)) || String(a.sprint || "").localeCompare(String(b.sprint || ""), void 0, { numeric: true }) || (a.ticket || 0) - (b.ticket || 0));
  }
  function groupRows2(rows) {
    const ordered = orderRows(rows);
    return KIND_ORDER.map((kind) => ({ kind, label: KIND_LABEL[kind], rows: ordered.filter((r) => r.kind === kind) })).filter((g) => g.rows.length);
  }
  function rowHref(row) {
    return row && row.href || "#";
  }
  var TYPE_LABEL = { failed: "Failed", merge: "Merge", uat: "UAT", not_ready: "Not ready", parked: "Parked" };
  var KIND_TO_TYPE = { failed: "failed", ready_to_merge: "merge", uat_waiting: "uat", not_ready: "not_ready" };
  var TYPE_COLOR = {
    failed: "background:var(--red-bg);color:var(--red)",
    merge: "background:var(--green-bg);color:var(--green)",
    uat: "background:var(--blue-bg);color:var(--blue)",
    not_ready: "background:var(--amber-bg);color:var(--amber)",
    parked: "background:var(--amber-bg);color:var(--amber)"
  };
  function rowType(row) {
    return row.type || KIND_TO_TYPE[row.kind] || "not_ready";
  }
  function ageText(ts, now) {
    const t = Date.parse(ts || "");
    if (isNaN(t))
      return "";
    const s = Math.max(0, Math.floor(((now == null ? Date.now() : now) - t) / 1e3));
    if (s < 60)
      return "just now";
    if (s < 3600)
      return Math.floor(s / 60) + "m ago";
    if (s < 86400)
      return Math.floor(s / 3600) + "h ago";
    return Math.floor(s / 86400) + "d ago";
  }
  function draftText(ts, now) {
    const t = Date.parse(ts || "");
    if (isNaN(t))
      return "";
    const d = Math.max(0, Math.floor(((now == null ? Date.now() : now) - t) / 864e5));
    return d < 1 ? "draft for less than a day" : "draft for " + d + (d === 1 ? " day" : " days");
  }
  function metaText(row, now) {
    const m = /^sprint-(\d+)/.exec(row.sprint || "");
    const age = rowType(row) === "not_ready" ? draftText(row.created_at, now) : ageText(row.created_at, now);
    return [row.project, m ? "Sprint " + m[1] : row.sprint, age].filter(Boolean).join(", ");
  }
  function summaryText2(summary) {
    const s = summary || {};
    const n = (v) => Number(v) || 0;
    return n(s.projects) + " projects, " + n(s.running) + " running, " + n(s.attention) + " need attention";
  }
  function actionHtml(a, rowId, primary) {
    const cls = "ov-act " + (primary ? "ov-act-primary" : "ov-act-ghost");
    if (a.href) {
      return '<a class="' + cls + '" data-ref="overview.needs-attention.action" data-action="' + esc5(a.type) + '" href="' + esc5(a.href) + '">' + esc5(a.label) + "</a>";
    }
    return '<button type="button" class="' + cls + '" data-ref="overview.needs-attention.action" data-action="' + esc5(a.type) + '" data-row="' + esc5(rowId) + '">' + esc5(a.label) + "</button>";
  }
  function lineText(row, now) {
    const m = /^sprint-(\d+)/.exec(row.sprint || "");
    const sprint = m ? "Sprint " + m[1] : row.sprint || "";
    const reason = String(row.reason || "").replace(/^Not ready: /, "");
    const age = rowType(row) === "not_ready" ? draftText(row.created_at, now) : ageText(row.created_at, now);
    const head = row.ticket != null ? "#" + row.ticket + " " + (row.title || "") : sprint;
    const parts = row.ticket != null ? [head, sprint, reason, age] : [head, reason, age];
    return parts.filter(Boolean).join(" \xB7 ");
  }
  function rowHtml3(row, now) {
    const type = rowType(row);
    const acts = row.actions || [];
    return '<li class="ov-row" data-ref="overview.needs-attention.row" data-kind="' + esc5(row.kind) + '" data-type="' + esc5(type) + '" data-id="' + esc5(row.id) + '"><span class="ov-pill" data-ref="overview.needs-attention.pill" style="' + TYPE_COLOR[type] + '">' + esc5(TYPE_LABEL[type]) + "</span>" + tagHtml(row.project, row.color, esc5) + '<a class="ov-row-link" href="' + esc5(rowHref(row)) + '"><span class="ov-what" data-ref="ov.attention.line">' + esc5(lineText(row, now)) + '</span></a><span class="ov-actions">' + acts.map((a, i) => actionHtml(a, row.id, i === acts.length - 1)).join("") + '</span><span class="ov-err" role="alert" hidden></span></li>';
  }
  function lastRunLine(r) {
    const head = r.project + (r.sprint != null ? " sprint " + r.sprint : "");
    const status = r.run_status || r.status;
    if (r.passed == null && r.failed == null && !r.finished_at) {
      return head + (status ? " " + status : " \u2014 no runs yet");
    }
    const when = r.finished_at ? new Date(r.finished_at) : null;
    const t = when && !isNaN(when.getTime()) ? " \xB7 finished " + when.toISOString().slice(0, 16).replace("T", " ") : "";
    return head + (status ? " " + status : "") + t + " \xB7 " + (r.passed || 0) + " passed, " + (r.failed || 0) + " failed";
  }
  function skippedHtml(skipped, open) {
    const list = Array.isArray(skipped) ? skipped : [];
    if (!list.length)
      return "";
    const name = (k) => {
      const m = /^sprint-(\d+)/.exec(k.sprint || "");
      return (k.project || "") + " " + (m ? "Sprint " + m[1] : k.sprint || "");
    };
    const head = list.length === 1 ? "1 skipped: " + name(list[0]) : list.length + " skipped";
    let html = '<div class="ov-skipped" data-ref="ov.skipped"><span>' + esc5(head) + ' \xB7 </span><button type="button" class="ov-link" data-action="skipped-toggle" aria-expanded="' + (open ? "true" : "false") + '">' + (open ? "Hide" : "Show") + "</button>";
    if (open) {
      html += '<ul class="ov-skipped-list">' + list.map((k) => "<li>" + esc5(name(k)) + ' <button type="button" class="ov-act" data-action="unskip" data-repo="' + esc5(k.repo) + '" data-sprint="' + esc5(k.sprint) + '">Bring back</button></li>').join("") + "</ul>";
    }
    return html + "</div>";
  }
  function listHtml(rows, lastResults, now) {
    const ordered = orderRows(rows);
    if (!ordered.length) {
      const last = (lastResults || []).filter((r) => r && r.project).map(lastRunLine);
      return '<p class="ov-empty" data-ref="overview.needs-attention.empty">Nothing needs attention' + (last.length ? " \u2014 last run: " + esc5(last.join("; ")) : "") + "</p>";
    }
    return '<ul class="ov-list">' + ordered.map((r) => rowHtml3(r, now)).join("") + "</ul>";
  }
  function slotsChipHtml(snap) {
    if (!snap || snap.provider !== "ica" || !snap.cap)
      return "";
    const used = snap.in_use || [];
    const lines = used.map((h) => [
      h.project || "unknown project",
      h.issue != null ? "#" + h.issue : "no ticket",
      h.role || "unknown role"
    ].join(" \xB7 "));
    const waiting = Number(snap.waiting || 0);
    lines.push(waiting + " waiting");
    const level = used.length >= snap.cap ? "amber" : "ok";
    return '<span class="ov-chip" data-ref="ov.ica-slots" data-provider="ica" data-level="' + level + '" title="' + esc5(lines.join("\n")) + '">ICA ' + used.length + " of " + snap.cap + " slots busy</span>";
  }
  async function _json2(url, init) {
    const r = await fetch(url, init);
    if (!r.ok)
      throw new Error(url + " \u2192 " + r.status);
    return r.json();
  }
  function snapshotRows(snapshot) {
    const snap = snapshot || {};
    const running = new Set((snap.running_sprints || []).map((r) => (r.repo || "") + "|" + r.sprint));
    return orderRows(snap.rows).filter((r) => !(r.kind === "not_ready" && (r.view_status === "running" || running.has((r.repo || "") + "|" + r.sprint))));
  }
  function renderAttention(snapshot, sinks, now) {
    const snap = snapshot || {};
    const rows = snapshotRows(snap);
    sinks.list(listHtml(rows, snap.last_results, now) + skippedHtml(snap.skipped, snap.skippedOpen), rows);
    const apiCount = snap.needs_attention_count != null ? snap.needs_attention_count : snap.count;
    const total = apiCount != null ? apiCount : rows.length;
    if (sinks.summary)
      sinks.summary(summaryText2({ ...snap.summary || {}, attention: total }));
    sinks.badge(String(total));
    return rows;
  }
  var _skippedOpen = false;
  function applyAttention(root2, data) {
    data = { ...data, skippedOpen: _skippedOpen };
    const soa = root2.querySelector('[data-ref="overview.signoff-all"]');
    if (soa) {
      renderButton(soa, data, () => openDialog(data, {
        fetch: (u, i) => fetch(u, i),
        doc: root2.ownerDocument || document,
        win: globalThis,
        snapshot: () => _json2("/api/overview/attention"),
        refresh: () => loadAttention(root2).catch(() => {
        })
      }));
    }
    const host = root2.querySelector('[data-ref="overview.needs-attention"]');
    const sum = root2.querySelector('[data-ref="overview.summary"]');
    const cnt = root2.querySelector('[data-ref="overview.needs-attention.count"]');
    renderAttention(data, {
      list: (html, rows) => {
        host.innerHTML = html;
        host._rows = rows;
      },
      summary: (t) => {
        if (sum)
          sum.textContent = t;
      },
      badge: (t) => {
        if (cnt)
          setCount(cnt, t);
      }
    });
  }
  async function loadAttention(root2, fetcher) {
    const data = await (fetcher || _json2)("/api/overview/attention");
    applyAttention(root2, data);
    return data;
  }
  function attentionSection(root2, fetcher) {
    const host = root2.querySelector('[data-ref="overview.needs-attention"]');
    const cnt = root2.querySelector('[data-ref="overview.needs-attention.count"]');
    const sec = createSection({
      host,
      statusEl: root2.querySelector('[data-ref="overview.needs-attention.status"]'),
      label: "Loading what needs you\u2026",
      noun: "what needs attention",
      shimmer: () => shimmerListHtml(4)
    });
    setCountPending(cnt);
    const reload = (o) => sec.load(
      ({ signal }) => (fetcher || _json2)("/api/overview/attention", { signal }),
      (data) => applyAttention(root2, data),
      o
    );
    return { section: sec, load: reload };
  }
  function autopilotChipText(ap) {
    if (!ap || !ap.active)
      return "";
    const d = new Date(ap.est_end || ap.stop_at || "");
    const t = isNaN(d.getTime()) ? "" : " \xB7 ends ~" + String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
    const n = Number(ap.project_count) || 0;
    return "Autopilot running \xB7 " + n + " project" + (n === 1 ? "" : "s") + t;
  }
  async function loadAutopilotChip(root2, fetcher) {
    const host = root2.querySelector('[data-ref="overview.autopilot-chip"]');
    if (!host)
      return;
    let text = "";
    try {
      text = autopilotChipText((await (fetcher || _json2)("/api/status")).autopilot);
    } catch (_) {
    }
    host.textContent = text;
    host.hidden = !text;
  }
  async function loadUsage(root2, fetcher) {
    const host = root2.querySelector('[data-ref="overview.usage"]');
    if (!host)
      return;
    try {
      host.innerHTML = slotsChipHtml(await (fetcher || _json2)("/api/llm/slots"));
    } catch (_) {
      host.innerHTML = "";
    }
  }
  function undoToast(doc, message, onUndo) {
    let box = doc.getElementById("ov-toasts");
    if (!box) {
      box = doc.createElement("div");
      box.id = "ov-toasts";
      box.setAttribute("style", "position:fixed;bottom:16px;left:50%;transform:translateX(-50%);z-index:1000");
      doc.body.appendChild(box);
    }
    const t = doc.createElement("div");
    t.setAttribute("role", "status");
    t.setAttribute("style", "display:flex;gap:12px;align-items:center;background:var(--text);color:var(--bg);padding:8px 14px;border-radius:8px;font-size:13px");
    const m = doc.createElement("span");
    m.textContent = message;
    const b = doc.createElement("button");
    b.type = "button";
    b.textContent = "Undo";
    b.setAttribute("data-action", "undo-skip");
    b.setAttribute("style", "font:inherit;background:none;border:0;color:inherit;text-decoration:underline;cursor:pointer");
    b.addEventListener("click", () => {
      t.remove();
      onUndo();
    });
    t.append(m, b);
    box.appendChild(t);
    setTimeout(() => t.remove(), 6e3);
  }
  async function _post5(url, body) {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!r.ok)
      throw new Error(await r.text() || "HTTP " + r.status);
  }
  function mount(root2) {
    const host = root2.querySelector('[data-ref="overview.needs-attention"]');
    host.addEventListener("click", async (ev) => {
      const el = ev.target.closest && ev.target.closest("button[data-action]");
      if (!el)
        return;
      const act = el.getAttribute("data-action");
      if (act === "skipped-toggle") {
        _skippedOpen = !_skippedOpen;
        return loadAttention(root2).catch(() => {
        });
      }
      if (act === "unskip") {
        try {
          await _post5("/api/overview/unskip", { project: el.getAttribute("data-repo"), sprint: el.getAttribute("data-sprint") });
        } catch (_) {
        }
        return loadAttention(root2).catch(() => {
        });
      }
      if (act !== "skip")
        return;
      const li = el.closest("li");
      const err = li.querySelector(".ov-err");
      const row = (host._rows || []).find((r) => r.id === el.getAttribute("data-row"));
      if (!row)
        return;
      el.disabled = true;
      try {
        await _post5("/api/overview/skip", { project: row.repo, sprint: row.sprint });
      } catch (e) {
        err.textContent = "Skip failed: " + (e && e.message ? e.message : e);
        err.hidden = false;
        el.disabled = false;
        return;
      }
      await loadAttention(root2).catch(() => {
      });
      undoToast(root2.ownerDocument || document, "Skipped " + row.sprint, async () => {
        try {
          await _post5("/api/overview/unskip", { project: row.repo, sprint: row.sprint });
        } catch (_) {
        }
        loadAttention(root2).catch(() => {
        });
      });
    });
    host.addEventListener("click", async (ev) => {
      const btn = ev.target.closest && ev.target.closest('button[data-action="retry"]');
      if (!btn)
        return;
      const li = btn.closest("li");
      const err = li.querySelector(".ov-err");
      const id = btn.getAttribute("data-row");
      const data = await _json2("/api/overview/attention").catch(() => null);
      const row = data && data.rows.find((r) => r.id === id);
      const act = row && row.actions.find((a) => a.type === "retry");
      if (!act) {
        err.textContent = "Row is no longer available.";
        err.hidden = false;
        return;
      }
      btn.disabled = true;
      try {
        const r = await fetch(act.url, {
          method: act.method,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(act.body)
        });
        if (!r.ok)
          throw new Error(await r.text() || "HTTP " + r.status);
        await loadAttention(root2);
      } catch (e) {
        err.textContent = "Retry failed: " + (e && e.message ? e.message : e);
        err.hidden = false;
        btn.disabled = false;
      }
    });
    loadUsage(root2);
    loadAutopilotChip(root2);
    if (globalThis.commanderOverviewTable)
      globalThis.commanderOverviewTable.loadProjects(root2);
    if (globalThis.commanderOverviewEnv)
      globalThis.commanderOverviewEnv.loadEnvironments(root2);
    return attentionSection(root2).load();
  }

  // apps/dashboard/static/src/overview/projects-table.js
  var projects_table_exports = {};
  __export(projects_table_exports, {
    COLUMNS: () => COLUMNS,
    EMPTY: () => EMPTY,
    fmtDuration: () => fmtDuration2,
    fmtLastRun: () => fmtLastRun2,
    fmtPct: () => fmtPct,
    legendText: () => legendText,
    loadProjects: () => loadProjects,
    progressHtml: () => progressHtml,
    progressSegments: () => progressSegments,
    rowHtml: () => rowHtml4,
    sprintCellHtml: () => sprintCellHtml,
    startedByText: () => startedByText,
    tableHtml: () => tableHtml
  });
  var EMPTY = "\u2014";
  var COLUMNS = [
    "Project",
    "Status",
    "Current sprint",
    "Progress",
    "Now on",
    "Last run",
    "Backlog",
    "1st pass"
  ];
  var STATUS_LABEL = { running: "Running", idle: "Idle", "uat-pending": "UAT pending" };
  function progressSegments(counts) {
    const c = counts || {};
    const n = (v) => {
      const x = Number(v);
      return Number.isFinite(x) && x > 0 ? x : 0;
    };
    const done = n(c.done), failed = n(c.failed), running = n(c.running);
    const total = Math.max(n(c.total), done + failed + running);
    if (!total)
      return { total: 0, done: 0, failed: 0, running: 0, doneCount: 0, failedCount: 0, runningCount: 0 };
    const pct = (v) => Math.round(v / total * 1e3) / 10;
    return {
      total,
      done: pct(done),
      failed: pct(failed),
      running: pct(running),
      doneCount: done,
      failedCount: failed,
      runningCount: running
    };
  }
  function val(v) {
    return v == null || v === "" || typeof v === "number" && !Number.isFinite(v) ? EMPTY : String(v);
  }
  function fmtPct(v) {
    return v == null || !Number.isFinite(Number(v)) ? EMPTY : Math.round(Number(v)) + "%";
  }
  function fmtLastRun2(ts) {
    if (!ts)
      return EMPTY;
    const d = new Date(ts);
    if (isNaN(d.getTime()))
      return EMPTY;
    const mon = d.toLocaleString("en-US", { month: "short" });
    const hm = String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
    const now = /* @__PURE__ */ new Date();
    const same = d.toDateString() === now.toDateString();
    return same ? "Today " + hm : mon + " " + d.getDate();
  }
  function startedByText(p) {
    if (!p.started_by)
      return EMPTY;
    const s = String(p.started_by);
    if (s === "ui")
      return "UI";
    if (s === "api")
      return "API";
    if (s.indexOf("claude-code") === 0)
      return "Claude Code";
    return s === "unknown" ? "unknown" : s;
  }
  function fmtDuration2(sec) {
    const n = Number(sec);
    if (!Number.isFinite(n) || n < 0)
      return "";
    const m = Math.round(n / 60);
    return m >= 60 ? Math.floor(m / 60) + "h " + String(m % 60).padStart(2, "0") + "m" : Math.max(m, 1) + "m";
  }
  function legendText(counts) {
    const s = progressSegments(counts);
    if (!s.total)
      return "";
    const queued = Math.max(0, s.total - s.doneCount - s.failedCount - s.runningCount);
    return [
      s.doneCount + " done",
      s.failedCount && s.failedCount + " failed",
      s.runningCount && s.runningCount + " running",
      queued && queued + " queued"
    ].filter(Boolean).join(", ");
  }
  function sprintHref(p, label) {
    const m = /^sprint-(\d+)/.exec(label || "");
    return m ? "/project/" + encodeURIComponent(p.slug || String(p.repo || "").split("/").pop()) + "/sprint-mgmt?sprint=" + m[1] : null;
  }
  function sprintName2(label) {
    return String(label || "").replace(/^sprint-/, "Sprint ");
  }
  function sprintCellHtml(p) {
    if (p.status === "uat-pending" && (p.uat_sprint || p.sprint)) {
      const label = p.uat_sprint || p.sprint;
      const href = sprintHref(p, label);
      const t = esc5(sprintName2(label)) + " \xB7 awaiting sign-off";
      return href ? '<a data-ref="overview.projects-table.sprint-link" href="' + esc5(href) + '">' + t + "</a>" : t;
    }
    if (p.status === "idle" && p.last_sprint) {
      return '<span data-ref="overview.projects-table.last-sprint" data-result="' + esc5(p.last_sprint.status) + '">Last sprint ' + esc5(p.last_sprint.status) + '</span><div class="ovt-sub">' + esc5(sprintName2(p.last_sprint.label)) + "</div>";
    }
    if (p.status === "running" && p.sprint) {
      const href = sprintHref(p, p.sprint);
      const t = esc5(val(p.sprint));
      return href ? '<a data-ref="overview.projects-table.sprint-link" href="' + esc5(href + "&view=run") + '">' + t + "</a>" : t;
    }
    return esc5(val(p.sprint));
  }
  function progressHtml(counts, opts) {
    const o = opts || {};
    const legend = legendText(counts);
    const s = progressSegments(counts);
    if (!s.total)
      return '<span data-ref="overview.projects-table.progress-empty">' + EMPTY + "</span>";
    const seg = (k, w, c, label) => w ? '<div data-ref="overview.projects-table.seg-' + k + '" style="width:' + w + "%;background:" + c + '" title="' + esc5(label) + '" aria-label="' + esc5(label) + '"></div>' : "";
    return '<div style="display:flex;align-items:center;gap:8px"><div class="ovt-bar" data-ref="overview.projects-table.bar">' + seg("done", s.done, "var(--green)", s.doneCount + " done") + seg("failed", s.failed, "var(--red)", s.failedCount + " failed") + seg("running", s.running, "var(--blue)", s.runningCount + " running") + '</div><span class="ovt-mono">' + (s.total ? s.doneCount + "/" + s.total : EMPTY) + "</span></div>" + (legend && !o.noLegend ? '<div class="ovt-sub" data-ref="overview.projects-table.legend">' + esc5(legend) + "</div>" : "");
  }
  function shownCounts(p) {
    const c = p.counts || {};
    if (p.status === "idle")
      return null;
    if (p.progress && Number.isFinite(p.progress.total)) {
      return Object.assign({}, c, { done: p.progress.done || 0, total: p.progress.total });
    }
    return p.counts;
  }
  function lastRunText(p) {
    const base = fmtLastRun2(p.last_run);
    const d = fmtDuration2(p.last_run_duration_sec);
    const text = d && base !== EMPTY ? base + ", " + d : base;
    const result = p.status === "idle" && p.last_sprint && p.last_sprint.status;
    return result && text !== EMPTY ? text + " \xB7 " + result : text;
  }
  function rowHtml4(p) {
    const status = STATUS_LABEL[p.status] || val(p.status);
    const now = p.now_on ? (p.now_on.issue != null ? "#" + p.now_on.issue + " " : "") + val(p.now_on.step) : EMPTY;
    return '<tr data-ref="overview.projects-table.row" data-repo="' + esc5(p.repo) + '"><td data-ref="overview.projects-table.project">' + swatchHtml(p.color) + "<strong>" + esc5(val(p.name)) + '</strong><div class="ovt-mono ovt-sub">' + esc5(val(p.repo)) + '</div></td><td data-ref="overview.projects-table.status"><span class="ov-chip" data-status="' + esc5(p.status) + '">' + esc5(status) + "</span>" + (p.status === "running" ? providerPillHtml(p.provider) : "") + '</td><td data-ref="overview.projects-table.sprint">' + sprintCellHtml(p) + '</td><td data-ref="overview.projects-table.progress">' + progressHtml(shownCounts(p)) + '</td><td data-ref="overview.projects-table.now-on">' + esc5(now) + '</td><td data-ref="overview.projects-table.last-run">' + esc5(lastRunText(p)) + '</td><td data-ref="overview.projects-table.backlog">' + esc5(val(p.backlog)) + '</td><td data-ref="overview.projects-table.first-pass">' + esc5(fmtPct(p.first_pass_rate)) + "</td></tr>";
  }
  function tableHtml(projects) {
    const rows = Array.isArray(projects) ? projects : [];
    return '<table class="ovt"><thead><tr>' + COLUMNS.map((c) => "<th>" + esc5(c) + "</th>").join("") + "</tr></thead><tbody>" + (rows.length ? rows.map(rowHtml4).join("") : '<tr><td colspan="' + COLUMNS.length + '" class="ov-empty">No projects.</td></tr>') + "</tbody></table>";
  }
  async function loadProjects(root2, fetcher, opts) {
    const host = root2.querySelector('[data-ref="overview.projects-table"]');
    if (!host)
      return null;
    const f = fetcher || (async (u, init) => {
      const r = await fetch(u, init);
      if (!r.ok)
        throw new Error(u + " \u2192 " + r.status);
      return r.json();
    });
    const sec = createSection({
      host,
      statusEl: root2.querySelector('[data-ref="overview.projects.status"]'),
      label: "Loading projects\u2026",
      noun: "projects",
      shimmer: () => shimmerTableHtml(COLUMNS, ["70%", "60%", "50%", "70%", "50%", "50%", "30%", "30%"], 4)
    });
    return sec.load(({ signal }) => f("/api/overview/projects", { signal }), (data) => {
      host.innerHTML = tableHtml(data.projects);
    }, opts);
  }

  // apps/dashboard/static/src/overview/environments.js
  var environments_exports = {};
  __export(environments_exports, {
    COLUMNS: () => COLUMNS2,
    EMPTY: () => EMPTY2,
    driftInfo: () => driftInfo,
    groupsFor: () => groupsFor,
    isProblem: () => isProblem,
    loadEnvironments: () => loadEnvironments,
    loadStates: () => loadStates,
    rowHtml: () => rowHtml5,
    shortSha: () => shortSha,
    sortCards: () => sortCards,
    statusKey: () => statusKey,
    tableHtml: () => tableHtml2
  });
  var EMPTY2 = "\u2014";
  var COLUMNS2 = ["Env", "Branch", "Commit", "Status", "Port", "Drift"];
  var ENV_ORDER = { prd: 0, uat: 1 };
  var STATUS = {
    running: { label: "Running", bg: "var(--green-bg)", fg: "var(--green)" },
    stopped: { label: "Stopped", bg: "var(--red-bg)", fg: "var(--red)" },
    unknown: { label: "Unknown", title: "Status unknown: this environment is not hosted on this machine, so its run state cannot be checked.", bg: "var(--surface-2)", fg: "var(--text-muted)" }
  };
  function statusKey(state) {
    return state === "running" ? "running" : state === "stopped" ? "stopped" : "unknown";
  }
  function shortSha(sha) {
    return sha ? String(sha).slice(0, 8) : EMPTY2;
  }
  function driftInfo(n) {
    if (typeof n !== "number" || !Number.isFinite(n) || n < 0)
      return { text: EMPTY2, behind: false };
    if (n === 0)
      return { text: "In sync", behind: false };
    return { text: n + " behind", behind: true };
  }
  function rowHtml5(card, state) {
    const k = statusKey(state);
    const s = STATUS[k];
    const d = driftInfo(card.commits_behind);
    const stale = card.drift_stale === true && typeof card.commits_behind === "number";
    const age = typeof card.drift_age_s === "number" ? " (checked " + Math.round(card.drift_age_s / 60) + " min ago)" : "";
    const tip = stale ? ' title="Drift is older than 5 minutes' + esc5(age) + '"' : "";
    const driftCell = d.text === EMPTY2 ? esc5(d.text) : '<span class="ov-chip" data-ref="overview.environments.drift"' + tip + ' style="' + (d.behind ? "background:var(--amber-bg);color:var(--amber)" : "background:var(--green-bg);color:var(--green)") + '">' + esc5(d.text) + "</span>";
    return '<tr data-ref="overview.environments.row" data-project="' + esc5(card.project) + '" data-env="' + esc5(card.env) + '"><td style="font-weight:600">' + esc5(card.env) + '</td><td class="ovt-mono">' + esc5(card.branch || EMPTY2) + '</td><td class="ovt-mono">' + esc5(k === "unknown" ? EMPTY2 : shortSha(card.git_sha)) + '</td><td><span class="ov-chip" data-status="' + k + '"' + (s.title ? ' title="' + esc5(s.title) + '"' : "") + ' style="background:' + s.bg + ";color:" + s.fg + '">' + s.label + '</span></td><td class="ovt-mono">' + esc5(card.port == null ? EMPTY2 : card.port) + "</td><td>" + driftCell + "</td></tr>";
  }
  function sortCards(cards) {
    return cards.slice().sort((a, b) => String(a.project).localeCompare(String(b.project)) || (ENV_ORDER[a.env] ?? 9) - (ENV_ORDER[b.env] ?? 9));
  }
  function isProblem(card, state) {
    const k = statusKey(state);
    return k === "stopped" || driftInfo(card.commits_behind).behind;
  }
  var NOT_SET_UP = "Not set up yet \xB7 Set up in More \u203A Deploy";
  function headingRow(info, first) {
    const color = info.color || "var(--text-muted)";
    return '<tr class="ovt-project" data-ref="overview.environments.group" data-project="' + esc5(info.project) + '"><th colspan="' + COLUMNS2.length + '" scope="colgroup" style="text-align:left;background:var(--surface-2);border-top:' + (first ? "0" : "3px solid var(--border)") + ";padding:" + (first ? "10px" : "22px") + ' 10px 10px">' + swatchHtml(info.color) + '<strong data-ref="overview.environments.name" style="font-size:17px;font-weight:700;color:var(--text)">' + esc5(info.name) + "</strong>" + (info.repo ? ' <span data-ref="overview.environments.repo" class="ovt-mono" style="font-size:13px;font-weight:400;margin-left:6px">' + esc5(info.repo) + "</span>" : "") + "</th></tr>";
  }
  function groupsFor(cards, projects) {
    const rows = sortCards(Array.isArray(cards) ? cards : []);
    const by = {};
    rows.forEach((c) => {
      (by[c.project] = by[c.project] || []).push(c);
    });
    if (Array.isArray(projects) && projects.length) {
      return projects.map((p) => ({ info: { project: p.project, name: p.name || p.project, repo: p.repo, color: p.color }, cards: by[p.project] || [] }));
    }
    return Object.keys(by).sort().map((k) => ({ info: { project: k, name: k, repo: by[k][0].repo }, cards: by[k] }));
  }
  function tableHtml2(cards, states, projects) {
    const groups = groupsFor(cards, projects);
    const st = states || {};
    if (!groups.length)
      return '<p class="ov-empty">No projects.</p>';
    let body = "";
    groups.forEach((g, i) => {
      body += headingRow(g.info, i === 0);
      if (!g.cards.length) {
        body += '<tr data-ref="overview.environments.not-set-up" data-project="' + esc5(g.info.project) + '"><td colspan="' + COLUMNS2.length + '" style="color:var(--text-sub)">' + esc5(NOT_SET_UP) + "</td></tr>";
      }
      g.cards.forEach((c) => {
        body += rowHtml5(c, st[c.project + "/" + c.env]);
      });
    });
    return '<table class="ovt" style="table-layout:fixed;width:100%"><thead><tr>' + COLUMNS2.map((c) => "<th>" + esc5(c) + "</th>").join("") + "</tr></thead><tbody>" + body + "</tbody></table>" + manageLink(groups[0].info.project);
  }
  function manageLink(project) {
    return '<div style="padding:8px 10px"><a class="ov-manage-link" data-ref="overview.environments.manage" href="/project/' + encodeURIComponent(project) + `/deploy" style="color:var(--text-sub);background:none;border:0;padding:0;text-decoration:none;font-size:inherit" onmouseover="this.style.textDecoration='underline'" onmouseout="this.style.textDecoration='none'">Manage in More \u203A Deploy</a></div>`;
  }
  async function defaultFetch(u, init) {
    const r = await fetch(u, init);
    if (!r.ok)
      throw new Error(u + " \u2192 " + r.status);
    return r.json();
  }
  async function loadStates(cards, f) {
    const states = {};
    await Promise.all(cards.map(async (c) => {
      const key = c.project + "/" + c.env;
      if (c.host !== "local") {
        states[key] = "unknown";
        return;
      }
      try {
        const r = await f("/api/projects/" + encodeURIComponent(c.project) + "/environments/" + encodeURIComponent(c.env) + "/run-state");
        states[key] = r && r.state;
      } catch (_) {
        states[key] = "unknown";
      }
    }));
    return states;
  }
  async function loadEnvironments(root2, fetcher, opts) {
    const host = root2.querySelector('[data-ref="overview.environments"]');
    if (!host)
      return null;
    const f = fetcher || defaultFetch;
    const sec = createSection({
      host,
      statusEl: root2.querySelector('[data-ref="overview.environments.status"]'),
      label: "Loading environments\u2026",
      noun: "environments",
      shimmer: () => shimmerTableHtml(COLUMNS2, ["40%", "60%", "60%", "60%", "40%", "50%"], 3)
    });
    return sec.load(({ signal }) => f("/api/deploy/overview", signal ? { signal } : void 0), async (data) => {
      const reg = data && Array.isArray(data.registered) ? new Set(data.registered) : null;
      const cards = (data && data.environments || []).filter((c) => c && c.project && c.env && (!reg || reg.has(c.project)));
      const projects = data && Array.isArray(data.projects) ? data.projects.filter((p) => !reg || reg.has(p.project)) : null;
      host.innerHTML = tableHtml2(cards, {}, projects);
      const states = await loadStates(cards, f);
      host.innerHTML = tableHtml2(cards, states, projects);
    }, opts);
  }

  // apps/dashboard/static/src/index.js
  failureDrawerInit();
  var root = typeof window !== "undefined" ? window : globalThis;
  root.colorizeLogLine = colorizeLogLine2;
  root.escapeLogHtml = escapeLogHtml;
  root.extractRaw = extractRaw;
  root.AGENT_NAMES = AGENT_NAMES;
  root.renderProgressActivity = renderProgressActivity2;
  root.updateProgressActivityLog = updateProgressActivityLog;
  root.patchProgressActivityInPlace = patchProgressActivityInPlace2;
  root.paToggleLog = paToggleLog;
  root.mountProgressActivity = mountProgressActivity2;
  root.patchProgressActivity = patchProgressActivity;
  root.patchProgressActivityStep = patchProgressActivityStep;
  root.unmountProgressActivity = unmountProgressActivity2;
  root.appendProgressActivityLog = appendProgressActivityLog2;
  root.getProgressActivityPayload = getProgressActivityPayload;
  root.BOARD_OVERLAY_PA_ID = BOARD_OVERLAY_PA_ID;
  injectProgressActivityCss();
  root.switchTab = switchTab2;
  root.toggleStabDropdown = toggleStabDropdown;
  root.closeAllStabDropdowns = closeAllStabDropdowns;
  root.parseUrl = parseUrl2;
  root.renderFirstView = renderFirstView;
  root.buildProjectSwitcherOptions = buildProjectSwitcherOptions;
  root.navigateToProject = navigateToProject;
  root.loadCommanderFeatures = loadCommanderFeatures;
  root.visibilityInterval = visibilityInterval;
  root.snavNavStatusFetch = snavNavStatusFetch;
  root.snavNavStatusCacheClear = snavNavStatusCacheClear;
  globalThis.switchTab = switchTab2;
  globalThis.toggleStabDropdown = toggleStabDropdown;
  globalThis.closeAllStabDropdowns = closeAllStabDropdowns;
  globalThis.parseUrl = parseUrl2;
  globalThis.buildProjectSwitcherOptions = buildProjectSwitcherOptions;
  globalThis.navigateToProject = navigateToProject;
  globalThis.loadCommanderFeatures = loadCommanderFeatures;
  globalThis.visibilityInterval = visibilityInterval;
  globalThis.snavNavStatusFetch = snavNavStatusFetch;
  globalThis.snavNavStatusCacheClear = snavNavStatusCacheClear;
  installVisibilityGuard();
  root.sprintCleanupPreview = sprintCleanupPreview;
  root.sprintCleanupConfirm = sprintCleanupConfirm;
  root.testFilesCleanupPreview = testFilesCleanupPreview;
  root.testFilesCleanupConfirm = testFilesCleanupConfirm;
  root.psStaleBranchesScan = psStaleBranchesScan;
  root.psPruneMergedBranches = psPruneMergedBranches;
  root.psCleanupLogClear = psCleanupLogClear;
  root.shouldShowSuggestion = shouldShowSuggestion;
  root.bcPickRepo = pickRepo;
  root.bcRejectedBlockHtml = rejectedBlockHtml;
  root.bcDraftCheckboxHtml = draftCheckboxHtml;
  root.deployChipHtml = deployChipHtml;
  root.deployDate = deployDate;
  root.confirmThen = confirmThen;
  root.psCleanupModalConfirm = psCleanupModalConfirm;
  root._psCleanupModalClose = _psCleanupModalClose;
  root._psCleanupPaneClose = _psCleanupPaneClose;
  root._psCleanupPaneConfirm = _psCleanupPaneConfirm;
  globalThis.sprintCleanupPreview = sprintCleanupPreview;
  globalThis.sprintCleanupConfirm = sprintCleanupConfirm;
  globalThis.testFilesCleanupPreview = testFilesCleanupPreview;
  globalThis.testFilesCleanupConfirm = testFilesCleanupConfirm;
  globalThis.psStaleBranchesScan = psStaleBranchesScan;
  globalThis.psPruneMergedBranches = psPruneMergedBranches;
  globalThis.psCleanupLogClear = psCleanupLogClear;
  globalThis.psCleanupModalConfirm = psCleanupModalConfirm;
  globalThis._psCleanupModalClose = _psCleanupModalClose;
  globalThis._psCleanupPaneClose = _psCleanupPaneClose;
  globalThis._psCleanupPaneConfirm = _psCleanupPaneConfirm;
  root.getEnvironment = getEnvironment;
  root.getVersion = getVersion;
  root.getSettings = getSettings;
  root.invalidateSettings = invalidateSettings;
  globalThis.getEnvironment = getEnvironment;
  globalThis.getVersion = getVersion;
  globalThis.getSettings = getSettings;
  globalThis.invalidateSettings = invalidateSettings;
  root.GH_AUTH_POLL_INTERVAL_MS = GH_AUTH_POLL_INTERVAL_MS;
  root.startGhAuthPoll = startGhAuthPoll;
  root.stopGhAuthPoll = stopGhAuthPoll;
  globalThis.GH_AUTH_POLL_INTERVAL_MS = GH_AUTH_POLL_INTERVAL_MS;
  globalThis.startGhAuthPoll = startGhAuthPoll;
  globalThis.stopGhAuthPoll = stopGhAuthPoll;
  root.fetchFailures = fetchFailures;
  root.failuresInit = failuresInit;
  root.failuresCategoryChange = failuresCategoryChange;
  globalThis.fetchFailures = fetchFailures;
  globalThis.failuresInit = failuresInit;
  globalThis.failuresCategoryChange = failuresCategoryChange;
  for (const k of ["projNavTop", "syncTopTabs", "setLiveState", "applyFailedBadge", "refreshFailedBadge", "histFilterChange"]) {
    root[k] = nav_exports[k];
    globalThis[k] = nav_exports[k];
  }
  globalThis.commanderShellCache = shell_cache_exports;
  globalThis.commanderHealth = createHealthTracker((ok) => setLiveState(ok));
  globalThis.commanderResync = resync_exports;
  globalThis.commanderStatus = getSharedStatusPoller();
  globalThis.runHeaderUpdate = runHeaderUpdate;
  globalThis.runHeaderInit = runHeaderInit;
  runHeaderInit();
  globalThis.apBannerInit = apBannerInit;
  globalThis.runTicketsUpdate = runTicketsUpdate;
  globalThis.runTicketsInit = runTicketsInit;
  runTicketsInit();
  apBannerInit();
  globalThis.runLogEventsUpdate = runLogEventsUpdate;
  globalThis.runLogEventsStop = runLogEventsStop;
  globalThis.runIdleUpdate = runIdleUpdate;
  runLogEventsInit();
  globalThis.baselineChipHtml = baselineChipHtml;
  logViewerInit();
  root.fetchRunReasoning = fetchRunReasoning;
  globalThis.fetchRunReasoning = fetchRunReasoning;
  root.startDevReportAutoRefresh = startDevReportAutoRefresh;
  root.REPORT_REFRESH_INTERVAL_MS = REPORT_REFRESH_INTERVAL_MS;
  globalThis.startDevReportAutoRefresh = startDevReportAutoRefresh;
  globalThis.REPORT_REFRESH_INTERVAL_MS = REPORT_REFRESH_INTERVAL_MS;
  root.showToast = showToast;
  root.toggleRowMenu = toggleRowMenu;
  root.closeIssueWithUndo = closeIssueWithUndo;
  for (const k of [
    "openBrowser",
    "closeBrowser",
    "chooseFolder",
    "goUp",
    "_envEnterFolder",
    "_fetchBrowserList"
  ]) {
    root[k] = folder_browser_exports[k];
  }
  root.createSseWatchdog = createSseWatchdog;
  root.wireBulkStreamWatchdog = wireBulkStreamWatchdog;
  root.showSseTimeoutError = showSseTimeoutError;
  root.BC_SSE_FIRST_FRAME_MS = BC_SSE_FIRST_FRAME_MS;
  root.BC_SSE_IDLE_MS = BC_SSE_IDLE_MS;
  root.connectBulkSse = connectBulkSse;
  globalThis.commanderOverview = needs_attention_exports;
  if (typeof window !== "undefined")
    window.snapshotProgress = snapshotProgress;
  globalThis.commanderOverviewTable = projects_table_exports;
  globalThis.commanderOverviewEnv = environments_exports;
  globalThis.commanderAutopilotNight = { mount: (root2) => mountNight(root2) };
})();
//# sourceMappingURL=bundle.js.map
