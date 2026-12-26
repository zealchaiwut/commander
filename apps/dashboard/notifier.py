"""Phone notifications for key run/sprint events (issue #2941).

Consumes the existing ``dispatch_events`` feed from a tick hook on the shared
``snapshot_cache`` loop (no new polling loop). Exactly four event types notify:
``ticket_failed``, ``run_finished``, ``run_stalled``, ``sprint_awaiting_signoff``.

Channels implement :class:`Notifier`:
* :class:`NtfyNotifier` POSTs to ``COMMANDER_NTFY_URL``; unset/empty -> no-op.
* :class:`WebPushNotifier` is registered only for a secure context (HTTPS).

Dedupe + the feed cursor are persisted in SQLite, so re-polling or a restart
never resends. Toggle defaults: all four event types ON.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Optional

import httpx

import db

_REPO = str(__import__("pathlib").Path(__file__).resolve().parent.parent.parent)
_SM_DIR = _REPO + "/services/sprint_manager"

logger = logging.getLogger("notifier")

import sys as _sys  # noqa: E402
for _p in (_REPO, _SM_DIR):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)

EVENT_TYPES = ("ticket_failed", "run_finished", "run_stalled", "sprint_awaiting_signoff")
DEFAULT_SETTINGS = {t: True for t in EVENT_TYPES}  # documented defaults: all on
SETTINGS_KEY = "notifications"
PUSH_SUBS_KEY = "notifications_push_subscriptions"
NTFY_KEY = "notifications_ntfy"  # {"topic": str, "server": str}
DEFAULT_NTFY_SERVER = "https://ntfy.sh"
_NTFY_TIMEOUT = 5.0


class Notifier:
    """Notification channel interface."""

    def send(self, title: str, body: str, link: str = "") -> None:
        raise NotImplementedError


class NtfyNotifier(Notifier):
    def __init__(self, url: Optional[str] = None):
        self._url = url

    @property
    def url(self) -> str:
        if self._url is not None:
            return (self._url or "").strip()
        stored = ntfy_url_from_settings()
        if stored:
            return stored
        return (os.environ.get("COMMANDER_NTFY_URL", "") or "").strip()

    def send(self, title: str, body: str, link: str = "") -> None:
        url = self.url
        if not url:
            return  # no-op: no HTTP call, no error
        headers = {"Title": title.encode("ascii", "replace").decode()}
        if link:
            headers["Click"] = link
        try:
            httpx.post(url, content=body.encode("utf-8"), headers=headers, timeout=_NTFY_TIMEOUT)
        except Exception:  # noqa: BLE001 — must never break the poller
            logger.warning("ntfy notification failed", exc_info=True)


class WebPushNotifier(Notifier):
    """Web Push channel; only constructed for secure contexts (see build_channels)."""

    def send(self, title: str, body: str, link: str = "") -> None:
        key = os.environ.get("COMMANDER_VAPID_PRIVATE_KEY", "")
        if not key:
            return
        try:
            import json as _json  # noqa: PLC0415
            from pywebpush import webpush, WebPushException  # type: ignore  # noqa: PLC0415
        except Exception:  # noqa: BLE001
            logger.warning("pywebpush unavailable; web push skipped")
            return
        for sub in list(get_push_subscriptions()):
            try:
                webpush(sub, _json.dumps({"title": title, "body": body, "url": link}),
                        vapid_private_key=key,
                        vapid_claims={"sub": os.environ.get("COMMANDER_VAPID_SUBJECT", "mailto:ops@localhost")})
            except WebPushException as exc:
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status in (404, 410):
                    remove_push_subscription(sub.get("endpoint"))
                    logger.info("removed expired push subscription (%s)", status)
                else:
                    logger.warning("web push delivery failed: %s", exc)
            except Exception:  # noqa: BLE001
                logger.warning("web push notification failed", exc_info=True)


def vapid_configured() -> bool:
    return bool(os.environ.get("COMMANDER_VAPID_PRIVATE_KEY") and os.environ.get("COMMANDER_VAPID_PUBLIC_KEY"))


def get_push_subscriptions() -> list:
    import settings_repo  # noqa: PLC0415
    cur = settings_repo.get_setting_scoped("global", PUSH_SUBS_KEY) or {}
    return list(cur.get("subscriptions") or [])


def remove_push_subscription(endpoint) -> None:
    import settings_repo  # noqa: PLC0415
    subs = [s for s in get_push_subscriptions() if s.get("endpoint") != endpoint]
    settings_repo.set_setting("global", PUSH_SUBS_KEY, {"subscriptions": subs})


def get_ntfy_config() -> dict:
    import settings_repo  # noqa: PLC0415
    cur = settings_repo.get_setting_scoped("global", NTFY_KEY) or {}
    return {"topic": str(cur.get("topic") or ""), "server": str(cur.get("server") or "")}


def put_ntfy_config(body: dict) -> dict:
    import settings_repo  # noqa: PLC0415
    topic = str(body.get("topic") or "").strip().strip("/")
    server = str(body.get("server") or "").strip().rstrip("/")
    if server and not server.lower().startswith(("http://", "https://")):
        raise ValueError("server must start with http:// or https://")
    if "/" in topic:
        raise ValueError("topic must not contain '/'")
    cfg = {"topic": topic, "server": server}
    settings_repo.set_setting("global", NTFY_KEY, cfg)
    return cfg


def ntfy_url_from_settings() -> str:
    try:
        cfg = get_ntfy_config()
    except Exception:  # noqa: BLE001
        return ""
    if not cfg["topic"]:
        return ""
    return f"{cfg['server'] or DEFAULT_NTFY_SERVER}/{cfg['topic']}"


def channel_status(secure_context: bool = False) -> dict:
    """Active channel: web_push (secure + VAPID + a subscription) > ntfy > none."""
    push_ok = bool(secure_context) and vapid_configured()
    has_sub = bool(push_ok and get_push_subscriptions())
    ntfy_on = bool(NtfyNotifier().url)
    active = "web_push" if has_sub else ("ntfy" if ntfy_on else "none")
    return {"active": active, "web_push_available": push_ok,
            "vapid_public_key": os.environ.get("COMMANDER_VAPID_PUBLIC_KEY", "") if push_ok else "",
            "ntfy": get_ntfy_config(), "ntfy_configured": ntfy_on}


def send_test(secure_context: bool = False) -> dict:
    """Send one test notification on the active channel only."""
    st = channel_status(secure_context)
    title, body, link = "Test notification", "Commander notifications are working.", _base_url()
    if st["active"] == "web_push":
        WebPushNotifier().send(title, body, link)
    elif st["active"] == "ntfy":
        url = NtfyNotifier().url
        try:
            r = httpx.post(url, content=body.encode(), headers={"Title": title, "Click": link}, timeout=_NTFY_TIMEOUT)
            if r.status_code >= 400:
                return {"ok": False, "channel": "ntfy", "detail": f"ntfy returned HTTP {r.status_code}"}
        except Exception as exc:  # noqa: BLE001
            logger.warning("ntfy test failed", exc_info=True)
            return {"ok": False, "channel": "ntfy", "detail": str(exc)}
    else:
        return {"ok": False, "channel": "none", "detail": "No notification channel configured"}
    return {"ok": True, "channel": st["active"]}


def build_channels(secure_context: bool = False) -> list[Notifier]:
    """ntfy always; Web Push is registered only when ``secure_context`` is true."""
    channels: list[Notifier] = [NtfyNotifier()]
    if secure_context:
        channels.append(WebPushNotifier())
    return channels


def register_push_subscription(subscription: dict, secure_context: bool) -> bool:
    """Store a Web Push subscription. Refused (False) outside a secure context."""
    if not secure_context:
        return False
    import settings_repo  # noqa: PLC0415
    cur = settings_repo.get_setting_scoped("global", PUSH_SUBS_KEY) or {}
    subs = [s for s in (cur.get("subscriptions") or []) if s.get("endpoint") != subscription.get("endpoint")]
    subs.append(subscription)
    settings_repo.set_setting("global", PUSH_SUBS_KEY, {"subscriptions": subs})
    return True


# ── Toggles (persisted server-side) ──────────────────────────────────────────

def get_settings() -> dict:
    import settings_repo  # noqa: PLC0415
    stored = settings_repo.get_setting_scoped("global", SETTINGS_KEY) or {}
    return {t: bool(stored.get(t, DEFAULT_SETTINGS[t])) for t in EVENT_TYPES}


def put_settings(body: dict) -> dict:
    import settings_repo  # noqa: PLC0415
    cur = get_settings()
    for k, v in body.items():
        if k in EVENT_TYPES and isinstance(v, bool):
            cur[k] = v
    settings_repo.set_setting("global", SETTINGS_KEY, cur)
    return cur


# ── Persisted dedupe + cursor ────────────────────────────────────────────────

def _ensure_tables(conn) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS notified_events ("
                 "event_id INTEGER NOT NULL, kind TEXT NOT NULL, sent_at TEXT NOT NULL, "
                 "PRIMARY KEY (event_id, kind))")
    conn.execute("CREATE TABLE IF NOT EXISTS notifier_state (k TEXT PRIMARY KEY, v INTEGER NOT NULL)")


_TS_CACHE: dict = {}


def _tailscale_host() -> str:
    """Tailscale MagicDNS name (or IP) of this machine; '' when unavailable. Cached."""
    if "host" in _TS_CACHE:
        return _TS_CACHE["host"]
    host = ""
    try:
        import json as _json  # noqa: PLC0415
        import shutil as _shutil  # noqa: PLC0415
        import subprocess as _sp  # noqa: PLC0415
        exe = _shutil.which("tailscale") or ("/usr/local/bin/tailscale" if os.path.exists("/usr/local/bin/tailscale") else "")
        if exe:
            # The macOS app binary crashes when started through its /usr/local/bin symlink.
            exe = os.path.realpath(exe)
            out = _sp.run([exe, "status", "--json"], capture_output=True, text=True, timeout=5).stdout
            me = (_json.loads(out) or {}).get("Self") or {}
            host = str(me.get("DNSName") or "").rstrip(".") or next(iter(me.get("TailscaleIPs") or []), "")
    except Exception:  # noqa: BLE001
        host = ""
    if host:
        _TS_CACHE["host"] = host  # do not cache a miss: tailscale may come up later
    return host


def _base_url() -> str:
    """Phone-reachable base URL: COMMANDER_PUBLIC_URL, else the Tailscale address."""
    explicit = (os.environ.get("COMMANDER_PUBLIC_URL") or "").strip().rstrip("/")
    if explicit:
        return explicit
    host = _tailscale_host()
    if host:
        return f"http://{host}:{os.environ.get('COMMANDER_PORT') or 8000}"
    return "http://localhost:8000"


def _kinds_for(ev: dict) -> list[str]:
    t, p = ev.get("type"), ev.get("payload") or {}
    if t == "ticket_failed":
        return ["ticket_failed"]
    if t == "run_interrupted":
        return ["server_restarted"]
    if t == "run_stopped" and p.get("stop_reason") == "stalled":
        return ["run_stalled"]
    if t == "run_finished":
        return ["run_finished"] + (["sprint_awaiting_signoff"] if p.get("status") == "done" else [])
    return []


def _phone_link(repo: str) -> str:
    """Phone Run page for the project's sprint."""
    slug = repo.split("/")[-1] if repo else ""
    if not slug:
        return _base_url()
    return f"{_base_url()}/project/{slug}/sprint-mgmt?view=run"


def build_message(kind: str, ev: dict) -> tuple[str, str, str]:
    """Title/body hold project, sprint and ticket number only (no logs, code or tokens)."""
    p = ev.get("payload") or {}
    repo, ticket = ev.get("project") or "", ev.get("ticket")
    sprint = str(p.get("sprint") or "")
    where = " · ".join(x for x in (repo.split("/")[-1], sprint) if x) or "Commander"
    link = _phone_link(repo)
    if kind == "ticket_failed":
        return (f"Ticket #{ticket} failed", where, link)
    if kind == "run_finished":
        if p.get("status") == "failed":
            return ("Sprint failed", where, link)
        return ("Run finished", where, link)
    if kind == "run_stalled":
        return ("Run stalled", where, link)
    if kind == "server_restarted":
        return ("Server restarted, run interrupted", where, link)
    return ("Sprint waiting for sign-off", where, link)


def process_new_events(channels: Optional[list[Notifier]] = None) -> int:
    """Notify for feed events past the persisted cursor. Returns notifications sent."""
    channels = channels if channels is not None else build_channels()
    with db.get_conn() as conn:
        _ensure_tables(conn)
        row = conn.execute("SELECT v FROM notifier_state WHERE k='cursor'").fetchone()
    if row is None:
        # First run: start from now so history is not blasted to the phone.
        events = db.get_dispatch_events(0, None, 100000)
        start = events[-1]["id"] if events else 0
        with db.get_conn() as conn:
            conn.execute("INSERT OR REPLACE INTO notifier_state (k, v) VALUES ('cursor', ?)", (start,))
            conn.commit()
        return 0
    cursor = row[0]
    events = db.get_dispatch_events(cursor, None)
    if not events:
        return 0
    enabled = get_settings()
    sent = 0
    for ev in events:
        for kind in _kinds_for(ev):
            with db.get_conn() as conn:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO notified_events (event_id, kind, sent_at) VALUES (?, ?, ?)",
                    (ev["id"], kind, datetime.now(timezone.utc).isoformat()))
                conn.commit()
                fresh = cur.rowcount == 1
            if not fresh or not enabled.get(kind, True):
                continue
            title, body, link = build_message(kind, ev)
            for ch in channels:
                try:
                    ch.send(title, body, link)
                except Exception:  # noqa: BLE001
                    logger.warning("notifier channel failed", exc_info=True)
            sent += 1
    with db.get_conn() as conn:
        conn.execute("INSERT OR REPLACE INTO notifier_state (k, v) VALUES ('cursor', ?)", (events[-1]["id"],))
        conn.commit()
    return sent


def tick() -> None:
    """Hook run by the shared snapshot_cache loop; never raises."""
    try:
        process_new_events()
    except Exception:  # noqa: BLE001
        logger.warning("notifier tick failed", exc_info=True)
