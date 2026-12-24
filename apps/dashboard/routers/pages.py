"""Page-serving handlers extracted from server.py (issue #1248).

All HTML page routes (GET /, /home, /overview, /project/*) and their
supporting helpers (_inject_version_into_html, _serve_html) live here.
server.py mounts this router; it contains no inline page-serving handler
definitions.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from services.logging import log as _slog

router = APIRouter(tags=["pages"])

_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

_HTML_NO_CACHE_HEADERS = {
    "Cache-Control": "no-cache, must-revalidate",
    "Pragma": "no-cache",
}

_VALID_PROJECT_TABS = {
    "sprint-mgmt", "tickets", "sprint-history",
    "notes", "settings", "global-settings", "roadmap",
    "bulk-create",  # mobile Create tab (#2939); desktop parseUrl already handles it
    "deploy",  # direct/deep-link support for the homepage deploy-status pill
    # "logs", "metrics", "status" removed in #2025 — kept as redirects below
}


def _compute_build_hash() -> str:
    """Compute an 8-char MD5 hash over all JS and CSS files in _STATIC_DIR."""
    h = hashlib.md5()
    for ext in ("*.js", "*.css"):
        for f in sorted(_STATIC_DIR.glob(ext)):
            try:
                h.update(f.read_bytes())
            except OSError:
                pass
    return h.hexdigest()[:8]


_BUILD_HASH: str = _compute_build_hash()


def _inject_version_into_html(html: str) -> str:
    """Inject ?v=<hash> query string on local /static/*.js and /static/*.css URLs."""
    pattern = r'((?:src|href)="(/static/[^"?]+\.(?:js|css))")'

    def _replacer(m: re.Match) -> str:
        attr_name = m.group(1).split("=")[0]  # src or href
        url = m.group(2)
        return f'{attr_name}="{url}?v={_BUILD_HASH}"'

    return re.sub(pattern, _replacer, html)


_PWA_HEAD = (
    '<link rel="manifest" href="/manifest.webmanifest">'
    '<meta name="theme-color" content="#F4F4F5">'  # M-Now.html > m.header background
    '<link rel="apple-touch-icon" sizes="180x180" href="/static/icons/apple-touch-icon.png">'
    '<meta name="apple-mobile-web-app-capable" content="yes">'
    '<meta name="apple-mobile-web-app-title" content="Commander">'
    '<meta name="mobile-web-app-capable" content="yes">'
    '<script src="/static/pwa-register.js" defer></script>'
)


def _inject_pwa_head(html: str) -> str:
    if 'rel="manifest"' in html:
        return html
    # Standalone safe-area insets need viewport-fit=cover on every page (#2983).
    html = re.sub(
        r'(<meta[^>]*name="viewport"[^>]*content="(?![^"]*viewport-fit))([^"]*)"',
        lambda m: f'{m.group(1)}{m.group(2)}, viewport-fit=cover"', html, count=1, flags=re.I)
    return re.sub(r"(<head[^>]*>)", lambda m: m.group(1) + _PWA_HEAD, html, count=1, flags=re.I)


_DRY_RUN_BADGE = (
    '<div id="dry-run-badge" role="status" style="position:fixed;top:0;right:0;z-index:2147483647;'
    'background:#b45309;color:#fff;font:700 12px/1 system-ui,sans-serif;letter-spacing:.08em;'
    'padding:6px 10px;border-bottom-left-radius:6px">DRY-RUN</div>'
)


def _inject_dry_run_badge(html: str) -> str:
    """Show a visible DRY-RUN badge when COMMANDER_TICKET_SINK=dry-run (#2961)."""
    import ticket_sink  # noqa: PLC0415
    if not ticket_sink.is_dry_run() or "dry-run-badge" in html:
        return html
    if re.search(r"</body>", html, flags=re.I):
        return re.sub(r"</body>", lambda m: _DRY_RUN_BADGE + m.group(0), html, count=1, flags=re.I)
    return html + _DRY_RUN_BADGE


def _serve_html(path: Path) -> HTMLResponse:
    """Read an HTML file, inject cache-busting version stamps, and serve with no-cache headers."""
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        raise HTTPException(status_code=404, detail="Not found")
    content = _inject_version_into_html(content)
    content = _inject_pwa_head(content)
    from routers.auth import inject_auth_script  # noqa: PLC0415
    content = inject_auth_script(content)
    content = _inject_dry_run_badge(content)
    return HTMLResponse(content=content, headers=_HTML_NO_CACHE_HEADERS)


# ── PWA (issue #2940) ─────────────────────────────────────────────────────────

_MANIFEST = {
    "name": "Commander",
    "short_name": "Commander",
    "start_url": "/",
    "scope": "/",
    "display": "standalone",
    "theme_color": "#F4F4F5",
    "background_color": "#F4F4F5",
    "icons": [
        {"src": "/static/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/static/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {"src": "/static/icons/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}


@router.get("/manifest.webmanifest")
async def manifest():
    return JSONResponse(_MANIFEST, media_type="application/manifest+json")


@router.get("/sw.js")
async def service_worker():
    """Served from the root so its scope covers the whole app."""
    return FileResponse(
        _STATIC_DIR / "sw.js", media_type="application/javascript",
        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
    )


# ── Page routes ───────────────────────────────────────────────────────────────

@router.get("/")
async def root(request: Request):
    _slog.event("route.entry", project="dashboard", request_id=request.state.request_id, route="/", method="GET")
    return _serve_html(_STATIC_DIR / "overview.html")


@router.get("/autopilot")
@router.get("/autopilot/{autopilot_id}")
async def autopilot_night_page(autopilot_id: str | None = None):
    """Autopilot night page (#3029): active run, else latest; or one run by id."""
    return _serve_html(_STATIC_DIR / "autopilot.html")


@router.get("/brief")
async def brief_redirect():
    """Legacy /brief bookmarks → daily brief home at /."""
    return RedirectResponse(url="/", status_code=301)


@router.get("/home")
async def home_redirect():
    return RedirectResponse(url="/", status_code=301)


@router.get("/overview")
async def overview_redirect():
    return RedirectResponse(url="/", status_code=301)


# ── /projects/ redirect — 301 to current /project/ UI ────────────────────────

@router.get("/projects/{path:path}")
async def projects_redirect(path: str):
    """Redirect /projects/<slug>/<tab> → /project/<slug>/<tab> (301)."""
    parts = [p for p in path.strip("/").split("/") if p]
    if len(parts) >= 2:
        slug, tab = parts[0], parts[1]
        return RedirectResponse(url=f"/project/{slug}/{tab}", status_code=301)
    elif len(parts) == 1:
        slug = parts[0]
        return RedirectResponse(url=f"/project/{slug}/sprint-mgmt", status_code=301)
    else:
        return RedirectResponse(url="/", status_code=301)


# Failures tab removed (#2493): History filtered to failed tickets replaces it.
_HISTORY_FAILED = "/project/{slug}/sprint-mgmt?view=history&filter=failed"


@router.get("/project/{slug}/failures")
async def project_slug_failures(slug: str):
    """Legacy Failures tab URL → History view with the failed filter applied."""
    return RedirectResponse(url=_HISTORY_FAILED.format(slug=slug), status_code=302)


# ── Slug-based project routes (/project/<slug>/...) ──────────────────────────

@router.get("/project/{slug}")
async def project_slug_no_tab(slug: str, request: Request):
    """Redirect bare /project/<slug> to /project/<slug>/sprint-mgmt, keeping the query (#3084)."""
    qs = request.url.query
    url = f"/project/{slug}/sprint-mgmt" + (f"?{qs}" if qs else "")
    return RedirectResponse(url=url, status_code=302)


@router.get("/project/{slug}/analytics")
async def project_slug_analytics(slug: str):
    """Retired standalone analytics page — redirect to Failures inbox."""
    return RedirectResponse(url=_HISTORY_FAILED.format(slug=slug), status_code=301)


# ── Removed-tab redirects (issue #2025) ──────────────────────────────────────
# Analytics (metrics), Logs, and Status deep-links redirect to Failures inbox.
# Backend routes for these areas are preserved in their respective routers.

@router.get("/project/{slug}/metrics")
async def project_slug_metrics(slug: str):
    """Analytics tab removed (#2025) — redirect to Failures inbox."""
    return RedirectResponse(url=_HISTORY_FAILED.format(slug=slug), status_code=302)


@router.get("/project/{slug}/logs")
async def project_slug_logs(slug: str, sprint: str = "", issue: int | None = None):
    """Sprint agent log page (#2838). Shows the sprint's per-ticket agent logs.

    Without ``sprint`` it falls back to the History tab, as before.
    """
    if not sprint:
        return RedirectResponse(url=_HISTORY_FAILED.format(slug=slug), status_code=302)
    import html as _html  # noqa: PLC0415
    from project_resolver import resolve_project_path  # noqa: PLC0415
    from log_source import read_log  # noqa: PLC0415
    if not re.match(r"^sprint-\d+(\.\d+)*$", sprint):
        raise HTTPException(status_code=400, detail=f"Invalid sprint label: {sprint!r}")
    root = resolve_project_path(slug)
    nums: list[int] = []
    if issue is not None:
        nums = [issue]
    else:
        try:
            import json  # noqa: PLC0415
            plan = root / ".commander" / "sprints" / f"{sprint}-plan.json"
            raw = json.loads(plan.read_text(encoding="utf-8")) if plan.exists() else {}
            tickets = raw if isinstance(raw, list) else (raw.get("tickets") or [])
            for t in tickets:
                n = t.get("number", t.get("ticket_id")) if isinstance(t, dict) else t
                if isinstance(n, int):
                    nums.append(n)
        except Exception:
            nums = []
    sections = []
    for n in nums:
        r = read_log("issue", root, label=sprint, issue_num=n, tail_lines=500)
        body = r.get("tail") if r.get("found") else "No log was kept for this ticket."
        sections.append(
            f'<section><h2>#{n}</h2><pre>{_html.escape(str(body))}</pre></section>')
    if not sections:
        sections.append("<p>No agent logs were found for this sprint.</p>")
    page = (
        "<!doctype html><html><head><meta charset=\"utf-8\">"
        f"<title>{_html.escape(sprint)} logs</title>"
        "<style>body{font:14px system-ui;margin:24px;max-width:1100px}"
        "pre{background:#f6f6f6;padding:12px;overflow:auto;white-space:pre-wrap}</style>"
        f"</head><body><h1>{_html.escape(sprint)} agent logs</h1>"
        f'<p><a href="{_HISTORY_FAILED.format(slug=_html.escape(slug))}">Back to History</a></p>'
        + "".join(sections) + "</body></html>"
    )
    return HTMLResponse(content=page, headers=_HTML_NO_CACHE_HEADERS)


@router.get("/project/{slug}/status")
async def project_slug_status(slug: str):
    """Status deep-link removed (#2025) — redirect to Failures inbox."""
    return RedirectResponse(url=_HISTORY_FAILED.format(slug=slug), status_code=302)


@router.get("/settings/dev-report")
async def settings_dev_report_page():
    """Dev Report, now a Global settings sub-section (#2860)."""
    return _serve_html(_STATIC_DIR / "report.html")


@router.get("/design")
async def design_page():
    """Storybook-style page showing every design-system component (#3002)."""
    return _serve_html(_STATIC_DIR / "design.html")


@router.get("/report")
async def report_page():
    """Old Dev Report URL — redirects to its Global settings home (#2860)."""
    return RedirectResponse(url="/settings/dev-report", status_code=302)


@router.get("/project/{slug}/{tab}")
async def project_slug_tab(slug: str, tab: str):
    """Serve the project chrome page for valid tabs; redirect invalid tabs to sprint-mgmt."""
    if tab not in _VALID_PROJECT_TABS:
        return RedirectResponse(url=f"/project/{slug}/sprint-mgmt", status_code=302)
    return _serve_html(_STATIC_DIR / "project.html")
