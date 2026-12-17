"""Bearer-token auth gate for write endpoints (issue #1864).

Reads COMMANDER_API_TOKEN from the environment at call time.
When set, POST/PUT/PATCH/DELETE requests must carry:
  Authorization: Bearer <token>
GET, HEAD, OPTIONS, and SSE paths are always open.
Requests from 127.0.0.1 / ::1 (same-host hooks) are exempt.
When the env var is unset, all requests pass through unchanged.

Token delivery to the browser (issue #1895): the token is NEVER emitted into
any served HTML or response body. An unauthenticated GET can always fetch the
dashboard pages, so inlining the secret there (the original #1864 approach)
leaked it to anyone who could load a page. Instead the injected script reads the
token from ``localStorage`` — the operator stores it once in their own browser
(``commanderSetApiToken('<token>')`` from the console, or the Settings field) —
and attaches it to non-GET fetches. No server-rendered secret, no sessions or
accounts (stays within the sanctioned single-static-token model).
"""
from __future__ import annotations

import hmac
import os
import re

from fastapi.responses import JSONResponse
from starlette.requests import Request


_WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
# request.client.host is always a resolved IP, never a hostname, so "localhost"
# could never match here — 127.0.0.1 / ::1 are the real same-host signals
# (issue #1893).
_LOCALHOST_HOSTS = frozenset({"127.0.0.1", "::1"})

# localStorage key the browser reads the token from (see inject_auth_script).
_TOKEN_STORAGE_KEY = "commander_api_token"


def warn_if_open() -> bool:
    """Log a loud warning at startup when write endpoints are unauthenticated."""
    if os.environ.get("COMMANDER_API_TOKEN", "").strip():
        return False
    import logging
    logging.getLogger(__name__).warning(
        "COMMANDER_API_TOKEN is not set: ALL write endpoints (dispatch, project "
        "init/delete, gh login) are open to anyone who can reach this port. "
        "Set a token, or COMMANDER_REQUIRE_TOKEN=1 to refuse writes without one."
    )
    return True


_READ_METHODS = frozenset({"GET", "HEAD"})
# Always reachable in read-token mode: monitoring (lookout) polls this without
# credentials, and it exposes only coarse status/uptime/DB state (issue #2403).
_READ_EXEMPT_PATHS = frozenset({"/api/health"})
# SSE endpoints the browser opens with EventSource, which cannot set headers.
# Only these may authenticate with ``?token=`` (issue #2403).
_SSE_PATH_SUFFIXES = ("/stream", "/console-stream", "/finish-stream")
_SSE_EXACT_PATHS = frozenset({"/events"})
_TRUTHY = ("1", "true", "yes", "on")


def token_required() -> bool:
    """Fail-closed mode: ENVIRONMENT=prd (explicit) or COMMANDER_REQUIRE_TOKEN=1."""
    if os.environ.get("COMMANDER_REQUIRE_TOKEN", "").strip().lower() in _TRUTHY:
        return True
    return os.environ.get("ENVIRONMENT", "").strip().lower() == "prd"


def auth_status() -> str:
    """'misconfigured' when a token is required but unset, else 'ok'/'open'."""
    if os.environ.get("COMMANDER_API_TOKEN", "").strip():
        return "ok"
    return "misconfigured" if token_required() else "open"


def read_token_enabled() -> bool:
    """Opt-in read gate (issue #2403). OFF unless COMMANDER_REQUIRE_READ_TOKEN is truthy."""
    return os.environ.get("COMMANDER_REQUIRE_READ_TOKEN", "").strip().lower() in _TRUTHY


def _read_token() -> str:
    """COMMANDER_READ_TOKEN, falling back to COMMANDER_API_TOKEN."""
    return (
        os.environ.get("COMMANDER_READ_TOKEN", "").strip()
        or os.environ.get("COMMANDER_API_TOKEN", "").strip()
    )


def _is_sse_path(path: str) -> bool:
    return path in _SSE_EXACT_PATHS or path.endswith(_SSE_PATH_SUFFIXES)


def _is_proxied(request: Request) -> bool:
    return any(
        h in request.headers
        for h in ("x-forwarded-for", "x-forwarded-host", "forwarded", "x-real-ip")
    )


_RUN_LOG_RE = re.compile(r"^/runs/[^/]+/[^/]+/[^/]+/log(/tail)?/?$")


def _is_gated_read_path(path: str) -> bool:
    """/api/*, /events, and the run-log / log-tail routes that live outside /api (#2953)."""
    return (
        path.startswith("/api/")
        or path == "/events"
        or path == "/logs/tail"
        or bool(_RUN_LOG_RE.match(path))
    )


def read_auth_gate(request: Request) -> JSONResponse | None:
    """Optional bearer check on GET/HEAD data + SSE routes (issue #2403).

    No-op unless ``COMMANDER_REQUIRE_READ_TOKEN`` is truthy. Scope is ``/api/*``
    and ``/events``; HTML pages and ``/static`` stay open (a browser navigation
    cannot send a header, and they carry no data). ``/api/health`` is exempt.
    SSE routes also accept ``?token=<token>`` because EventSource cannot set
    headers. Un-proxied 127.0.0.1/::1 callers are exempt, as for writes.
    Fails closed (503) when enabled but no token is configured.
    """
    if not read_token_enabled() or request.method.upper() not in _READ_METHODS:
        return None
    path = request.url.path
    if path in _READ_EXEMPT_PATHS or not _is_gated_read_path(path):
        return None
    token = _read_token()
    if not token:
        return JSONResponse(
            {"detail": "COMMANDER_REQUIRE_READ_TOKEN is set but no read/API token is configured"},
            status_code=503,
        )
    client_host = request.client.host if request.client else ""
    if client_host in _LOCALHOST_HOSTS and not _is_proxied(request):
        return None
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer ") and hmac.compare_digest(auth_header[7:], token):
        return None
    if _is_sse_path(path):
        q = request.query_params.get("token", "")
        if q and hmac.compare_digest(q, token):
            return None
    return JSONResponse({"detail": "Unauthorized"}, status_code=401)


_SIMPLE_CONTENT_TYPES = (
    "text/plain",
    "application/x-www-form-urlencoded",
    "multipart/form-data",
)
# GitHub-state-changing writes: reject no-preflight ("simple") content types so
# a cross-site page cannot fire them without a CORS preflight (issue #2951).
_GH_WRITE_PATH_RE = re.compile(
    r"/(uat-signoff|finish|finish-bg|dispatch)/?$"
)


def simple_content_type_gate(request: Request) -> JSONResponse | None:
    """Return 415 for text/plain / form bodies on GitHub-mutating writes."""
    if request.method.upper() != "POST":
        return None
    if not _GH_WRITE_PATH_RE.search(request.url.path):
        return None
    ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if ctype in _SIMPLE_CONTENT_TYPES:
        return JSONResponse(
            {"detail": "Unsupported Media Type: use application/json"},
            status_code=415,
        )
    return None


def bearer_auth_gate(request: Request) -> JSONResponse | None:
    """Return a 401 JSONResponse if auth fails, or None to pass through."""
    if (denied := read_auth_gate(request)) is not None:
        return denied
    token = os.environ.get("COMMANDER_API_TOKEN", "").strip()
    is_write = request.method.upper() in _WRITE_METHODS
    if not token:
        # Fail closed on PRD / COMMANDER_REQUIRE_TOKEN=1: refuse remote writes
        # when no token is configured. Un-proxied loopback stays allowed.
        if is_write and token_required():
            client_host = request.client.host if request.client else ""
            if client_host in _LOCALHOST_HOSTS and not _is_proxied(request):
                return None
            return JSONResponse(
                {"detail": "COMMANDER_API_TOKEN is not configured; write endpoints are disabled "
                           "(ENVIRONMENT=prd or COMMANDER_REQUIRE_TOKEN=1). Set the token and restart."},
                status_code=503,
            )
        return None

    if not is_write:
        return None

    client_host = request.client.host if request.client else ""
    # A same-host reverse proxy (tailscale serve, nginx) makes every remote
    # request look like 127.0.0.1. Hooks never send forwarding headers, so a
    # request that carries them came through a proxy and is not exempt.
    proxied = any(
        h in request.headers
        for h in ("x-forwarded-for", "x-forwarded-host", "forwarded", "x-real-ip")
    )
    if client_host in _LOCALHOST_HOSTS and not proxied:
        return None

    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        presented = auth_header[7:]
        # Constant-time compare so the equality check cannot be used as a
        # byte-by-byte timing oracle to recover the token (issue #1892).
        if hmac.compare_digest(presented, token):
            return None

    return JSONResponse({"detail": "Unauthorized"}, status_code=401)


def require_config_write(request: Request) -> None:
    """FastAPI dependency for endpoints that persist shell-executed config.

    Deploy config (``start_script``/``stop_script``), env-var files and
    environment paths lead to command execution, so they are protected
    independently of the global middleware (issue #2414):

    * ``COMMANDER_API_TOKEN`` set -> same rule as ``bearer_auth_gate``.
    * token unset                 -> only same-host, un-proxied callers; a
      remote caller gets 403 instead of an open write.
    """
    from fastapi import HTTPException  # noqa: PLC0415

    token = os.environ.get("COMMANDER_API_TOKEN", "").strip()
    if token:
        resp = bearer_auth_gate(request)
        if resp is not None:
            raise HTTPException(status_code=resp.status_code, detail="Unauthorized")
        return
    client_host = request.client.host if request.client else ""
    proxied = any(
        h in request.headers
        for h in ("x-forwarded-for", "x-forwarded-host", "forwarded", "x-real-ip")
    )
    # "testclient" is Starlette's in-process TestClient peer, never a real socket.
    if client_host in (_LOCALHOST_HOSTS | {"testclient"}) and not proxied:
        return
    raise HTTPException(
        status_code=403,
        detail="Config writes require COMMANDER_API_TOKEN when called remotely",
    )


def inject_auth_script(html: str) -> str:
    """Inject a fetch-patching <script> into served HTML (issue #1895).

    The script carries NO secret. It reads the bearer token from
    ``localStorage`` at request time and adds ``Authorization: Bearer <token>``
    to every non-GET fetch. It also exposes ``window.commanderSetApiToken`` /
    ``window.commanderClearApiToken`` so the operator can store the token in
    their own browser once. When ``COMMANDER_API_TOKEN`` is unset the whole
    scheme is a no-op, but the (secretless) script is still safe to inject, so
    it is injected unconditionally — the served HTML never depends on the token.
    """
    key = _TOKEN_STORAGE_KEY
    script = (
        "<script>(function(){"
        "var K=" + repr(key) + ";"
        "window.commanderSetApiToken=function(t){"
        "try{localStorage.setItem(K,t);}catch(e){}"
        "};"
        "window.commanderClearApiToken=function(){"
        "try{localStorage.removeItem(K);}catch(e){}"
        "};"
        "var _f=window.fetch;"
        "window.fetch=function(u,o){"
        "var r=(u&&typeof u==='object'&&typeof u.method==='string'&&u.headers)?u:null;"
        "o=o||{};"
        "var m=(o.method||(r&&r.method)||'GET').toUpperCase();"
        "var us=(r&&r.url)||(typeof u==='string'?u:(u&&u.href)||'');"
        "var rd=(m==='GET'||m==='HEAD')&&(us.indexOf('/api/')===0||(typeof location==='object'&&us.indexOf(location.origin+'/api/')===0))&&us.indexOf('/api/health')!==0;"
        "if((m!=='GET'&&m!=='HEAD'&&m!=='OPTIONS')||rd){"
        "var t=null;try{t=localStorage.getItem(K);}catch(e){}"
        "if(t){"
        "var h=new Headers(o.headers||(r&&r.headers)||undefined);"
        "if(!h.has('Authorization')){h.set('Authorization','Bearer '+t);}"
        "o=Object.assign({},o,{headers:h});"
        "}"
        "}"
        "return _f.call(this,u,o);"
        "};"
        "var _E=window.EventSource;"
        "if(_E){window.EventSource=function(u,c){"
        "try{var t=localStorage.getItem(K);"
        "var a=new URL(u,location.href);"
        "if(t&&a.origin===location.origin&&!a.searchParams.has('token')){a.searchParams.set('token',t);u=a.pathname+a.search;}"
        "}catch(e){}"
        "return new _E(u,c);};"
        "window.EventSource.prototype=_E.prototype;"
        "window.EventSource.CONNECTING=0;window.EventSource.OPEN=1;window.EventSource.CLOSED=2;}"
        "}());</script>"
    )
    return html.replace("</head>", script + "</head>", 1)
