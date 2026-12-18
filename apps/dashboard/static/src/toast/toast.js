/* Toast notifications — extracted from project.html inline script (issue #2412).
 * Behaviour unchanged; exposed as window.showToast from src/index.js. */
var ICONS = {
  success: 'ti-circle-check',
  error:   'ti-circle-x',
  info:    'ti-info-circle',
  warning: 'ti-alert-triangle'
};
var VALID_KINDS = ['success', 'error', 'info', 'warning'];
var MAX_TOASTS = 5;
var AUTO_DISMISS_MS = 4000;

function escapeHtml(str) {
  var d = document.createElement('div');
  d.textContent = str;
  return d.innerHTML;
}

function removeToast(toast) {
  if (!toast.isConnected) return;
  toast.classList.add('toast-removing');
  toast.addEventListener('animationend', function () {
    if (toast.parentNode) toast.parentNode.removeChild(toast);
  }, { once: true });
}

export function showToast(message, kind, action, opts) {
  var dismissMs = (opts && opts.duration) || AUTO_DISMISS_MS;
  if (VALID_KINDS.indexOf(kind) === -1) kind = 'info';

  var container = document.getElementById('toast-container');
  var existing = container.querySelectorAll('.toast:not(.toast-removing)');
  if (existing.length >= MAX_TOASTS) {
    removeToast(existing[0]);
  }

  var toast = document.createElement('div');
  toast.className = 'toast toast-' + kind;
  toast.setAttribute('role', 'alert');

  var iconEl = document.createElement('i');
  iconEl.className = 'ti ' + ICONS[kind] + ' toast-icon';
  iconEl.setAttribute('aria-hidden', 'true');

  var bodyEl = document.createElement('div');
  bodyEl.className = 'toast-body';

  var msgEl = document.createElement('div');
  msgEl.className = 'toast-message';
  msgEl.innerHTML = escapeHtml(message);
  bodyEl.appendChild(msgEl);

  if (action && action.label && typeof action.handler === 'function') {
    var actionBtn = document.createElement('button');
    actionBtn.className = 'toast-action';
    actionBtn.type = 'button';
    actionBtn.textContent = action.label;
    actionBtn.addEventListener('click', function () {
      removeToast(toast);
      action.handler();
    });
    bodyEl.appendChild(actionBtn);
  }

  var dismissBtn = document.createElement('button');
  dismissBtn.className = 'toast-dismiss';
  dismissBtn.type = 'button';
  dismissBtn.setAttribute('aria-label', 'Dismiss');
  dismissBtn.textContent = '×';
  dismissBtn.addEventListener('click', function () {
    removeToast(toast);
  });

  toast.appendChild(iconEl);
  toast.appendChild(bodyEl);
  toast.appendChild(dismissBtn);

  var timerId = setTimeout(function () { removeToast(toast); }, dismissMs);

  toast.addEventListener('mouseenter', function () {
    clearTimeout(timerId);
  });
  toast.addEventListener('mouseleave', function () {
    timerId = setTimeout(function () { removeToast(toast); }, dismissMs);
  });

  container.appendChild(toast);
}
