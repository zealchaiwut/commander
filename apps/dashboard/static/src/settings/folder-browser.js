/* Environment folder browser (issues #643, #2412) — extracted from project.html.
 *
 * The inline version defined openBrowser/goUp/_envEnterFolder/_fetchBrowserList
 * and then overrode the latter three with a "direct" fetch variant. Only the
 * final (effective) behaviour is kept here. Exposed on window from index.js
 * because the rendered markup calls them via inline onclick handlers.
 */
let _envBrowserTargetInput = null;
let _envBrowserCurrentPath = "";

export function _getBrowserState() {
  return { target: _envBrowserTargetInput, path: _envBrowserCurrentPath };
}

export function openBrowser(inputId) {
  _envBrowserTargetInput = inputId;
  const inp = document.getElementById(inputId);
  _envBrowserCurrentPath = inp ? inp.value || "~" : "~";
  document.getElementById("envBrowserTitle").textContent =
    "Select folder for " + inputId.replace("ps-env-path-", "");
  document.getElementById("envBrowserModal").classList.add("open");
  _fetchBrowserList(_envBrowserCurrentPath);
}

export function closeBrowser() {
  document.getElementById("envBrowserModal").classList.remove("open");
  _envBrowserTargetInput = null;
}

export function chooseFolder() {
  if (_envBrowserTargetInput) {
    const inp = document.getElementById(_envBrowserTargetInput);
    if (inp) inp.value = _envBrowserCurrentPath;
  }
  closeBrowser();
}

export function goUp() {
  if (!_envBrowserCurrentPath || _envBrowserCurrentPath === "~") return;
  const parts = _envBrowserCurrentPath.split("/");
  parts.pop();
  const parent = parts.join("/") || "/";
  _envBrowserCurrentPath = parent;
  return _fetchBrowserList(parent);
}

export function _envEnterFolder(path) {
  _envBrowserCurrentPath = path;
  return _fetchBrowserList(path);
}

export function _fetchBrowserList(path) {
  const list = document.getElementById("envBrowserList");
  list.innerHTML =
    '<div class="ps-fs-row" style="cursor:default;color:var(--text-sub)"><i class="ti ti-loader-2"></i><span class="ps-fs-name">Loading…</span></div>';
  return fetch("/api/fs/list?path=" + encodeURIComponent(path))
    .then((r) => r.json())
    .then((data) => {
      _envBrowserCurrentPath = data.current || path;
      _renderBrowserList(data.entries || [], data.current || path);
    })
    .catch(() => {});
}

export function _renderBrowserList(entries, currentPath) {
  const list = document.getElementById("envBrowserList");
  const pathBar = document.getElementById("envBrowserPath");
  const selected = document.getElementById("envBrowserSelected");

  pathBar.textContent = currentPath || "~";
  selected.textContent = currentPath || "~";

  let html = "";
  if (currentPath && currentPath !== "~") {
    html +=
      '<div class="ps-fs-row up" onclick="goUp()"><i class="ti ti-corner-left-up"></i><span class="ps-fs-name">..</span></div>';
  }
  if (!entries || entries.length === 0) {
    html +=
      '<div class="ps-fs-row" style="cursor:default;color:var(--text-sub)"><i class="ti ti-folder-off"></i><span class="ps-fs-name">No subfolders</span></div>';
  }
  entries.forEach(function (e) {
    const escapedPath = e.path.replace(/'/g, "\\'");
    html +=
      '<div class="ps-fs-row folder" onclick="_envEnterFolder(\'' +
      escapedPath +
      '\')"><i class="ti ti-folder"></i><span class="ps-fs-name">' +
      e.name +
      '</span><span class="enter">›</span></div>';
  });
  list.innerHTML = html;
}
