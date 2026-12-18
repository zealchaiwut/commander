"""Host-header allow-list (issue #2414) — DNS-rebinding defence.

Without this, a hostile page can rebind its own DNS name to the dashboard's IP
and read GET responses (or issue writes when no ``COMMANDER_API_TOKEN`` is set).
Rejecting unknown ``Host`` headers closes that.

Allowed hosts = defaults + ``COMMANDER_ALLOWED_HOSTS`` (comma-separated, may use
``*.example.com`` wildcards; ``*`` disables the check). IP-literal Host headers
are always allowed: rebinding needs a *hostname*, and the dashboard is reached
by raw IP over Tailscale.
"""
from __future__ import annotations

import ipaddress
import os
import socket

from starlette.middleware.trustedhost import TrustedHostMiddleware

DEFAULT_ALLOWED_HOSTS = (
    "localhost",
    "127.0.0.1",
    "[::1]",
    "100.103.104.41",  # tailnet address
    "*.ts.net",  # tailnet MagicDNS names
    "*.local",  # mDNS / Bonjour
    "testserver",  # starlette TestClient
)


def allowed_hosts() -> list[str]:
    hosts = list(DEFAULT_ALLOWED_HOSTS)
    try:
        name = socket.gethostname().strip().lower()
        if name:
            hosts.append(name)
    except OSError:
        pass
    extra = os.environ.get("COMMANDER_ALLOWED_HOSTS", "")
    hosts.extend(h.strip().lower() for h in extra.split(",") if h.strip())
    return hosts


def _host_only(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("["):
        end = raw.find("]")
        return raw[: end + 1] if end != -1 else raw
    if raw.count(":") == 1:
        return raw.split(":", 1)[0]
    return raw


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


class CommanderTrustedHostMiddleware(TrustedHostMiddleware):
    """TrustedHostMiddleware that also admits IP-literal Host headers."""

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket") and not self.allow_any:
            raw = dict(scope.get("headers") or []).get(b"host", b"").decode("latin-1")
            host = _host_only(raw)
            if host and _is_ip_literal(host):
                await self.app(scope, receive, send)
                return
        await super().__call__(scope, receive, send)
