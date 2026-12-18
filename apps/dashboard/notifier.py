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
        raw = self._url if self._url is not None else os.environ.get("COMMANDER_NTFY_URL", "")
        return (raw or "").strip()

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
            from pywebpush import webpush  # type: ignore  # noqa: PLC0415
            import settings_repo  # noqa: PLC0415
            subs = settings_repo.get_setting_scoped("global", PUSH_SUBS_KEY) or {}
            for sub in (subs.get("subscriptions") or []):
                webpush(sub, _json.dumps({"title": title, "body": body, "url": link}),
                        vapid_private_key=key,
                        vapid_claims={"sub": os.environ.get("COMMANDER_VAPID_SUBJECT", "mailto:ops@localhost")})
        except Exception:  # noqa: BLE001
            logger.warning("web push notification failed", exc_info=True)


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


def _base_url() -> str:
    return (os.environ.get("COMMANDER_PUBLIC_URL") or "http://localhost:8000").rstrip("/")


def _kinds_for(ev: dict) -> list[str]:
    t, p = ev.get("type"), ev.get("payload") or {}
    if t == "ticket_failed":
        return ["ticket_failed"]
    if t == "run_stopped" and p.get("stop_reason") == "stalled":
        return ["run_stalled"]
    if t == "run_finished":
        return ["run_finished"] + (["sprint_awaiting_signoff"] if p.get("status") == "done" else [])
    return []


def build_message(kind: str, ev: dict) -> tuple[str, str, str]:
    p = ev.get("payload") or {}
    repo, ticket, run_id = ev.get("project") or "", ev.get("ticket"), ev.get("run_id")
    run_link = f"{_base_url()}/api/sprints/dispatch/{run_id}" if run_id else _base_url()
    sprint = p.get("sprint") or ""
    if kind == "ticket_failed":
        link = f"https://github.com/{repo}/issues/{ticket}" if repo and ticket else run_link
        detail = str(p.get("detail") or "")[:200]
        return (f"Ticket #{ticket} failed", f"Step {ev.get('step') or '?'} failed. {detail}".strip(), link)
    if kind == "run_finished":
        return ("Run finished", f"Run {run_id} finished with status {p.get('status') or 'unknown'}.", run_link)
    if kind == "run_stalled":
        return ("Run stalled", f"Run {run_id} stalled at step {ev.get('step') or '?'}.", run_link)
    return ("Sprint waiting for sign-off", f"Run {run_id} completed; the sprint is awaiting your sign-off.", run_link)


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
