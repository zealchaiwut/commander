"""Phone push notifications (issue #2984). In-process; httpx/webpush mocked; no live HTTP."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

import pytest

_ROOT = Path(__file__).resolve().parent.parent
for _p in (_ROOT, _ROOT / "apps" / "dashboard", _ROOT / "services" / "sprint_manager"):
    sys.path.insert(0, str(_p))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")


@pytest.fixture
def env(monkeypatch, tmp_path):
    import db as _db
    import settings_repo
    monkeypatch.setattr(_db, "DB_PATH", tmp_path / "t.db")
    store = {}
    monkeypatch.setattr(settings_repo, "get_setting_scoped",
                        lambda scope, key, project=None: store.get((scope, key, project), {}))
    monkeypatch.setattr(settings_repo, "set_setting",
                        lambda scope, key, value, project=None: store.__setitem__((scope, key, project), value))
    for k in ("COMMANDER_NTFY_URL", "COMMANDER_VAPID_PRIVATE_KEY", "COMMANDER_VAPID_PUBLIC_KEY"):
        monkeypatch.delenv(k, raising=False)
    import notifier
    notifier.process_new_events([])
    return _db, notifier, store


@pytest.fixture
def client(env):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers import settings as rs
    app = FastAPI()
    app.include_router(rs.router)
    return TestClient(app)


def _fake_pywebpush(monkeypatch):
    """Stand-in for the optional pywebpush package so tests need no install."""
    import types
    mod = types.ModuleType("pywebpush")

    class WebPushException(Exception):
        def __init__(self, msg, response=None):
            super().__init__(msg)
            self.response = response
    mod.WebPushException = WebPushException
    mod.webpush = MagicMock()
    monkeypatch.setitem(sys.modules, "pywebpush", mod)
    return mod


def _emit(db):
    db.record_dispatch_event("ticket_failed", project="o/a", run_id="r1", ticket=7, step="coder", payload={"detail": "boom"})
    db.record_dispatch_event("run_stopped", project="o/a", run_id="r1", payload={"stop_reason": "stalled"})
    db.record_dispatch_event("run_finished", project="o/a", run_id="r1", payload={"status": "done"})
    db.record_dispatch_event("step_started", project="o/a", run_id="r1", ticket=7, step="coder")


def _run(notifier, ntfy_url="http://ntfy.invalid/t"):
    with patch("notifier.httpx.post") as post:
        n = notifier.process_new_events([notifier.NtfyNotifier(ntfy_url)])
    return n, post


def test_ac1_only_four_event_types_notify(env):
    db, notifier, _ = env
    _emit(db)
    n, post = _run(notifier)
    assert n == 4 and post.call_count == 4
    titles = {c.kwargs["headers"]["Title"] for c in post.call_args_list}
    assert titles == {"Ticket #7 failed", "Run finished", "Run stalled", "Sprint waiting for sign-off"}


def test_ac2_dedupe_on_replay(env):
    db, notifier, _ = env
    _emit(db)
    _run(notifier)
    with db.get_conn() as c:
        c.execute("UPDATE notifier_state SET v=0 WHERE k='cursor'")
        c.commit()
    n, post = _run(notifier)
    assert n == 0 and post.call_count == 0


def test_ac3_vapid_absent_means_unavailable_no_crash(env, client):
    r = client.get("/api/notifications/channel", params={"secure_context": "true"})
    assert r.status_code == 200 and r.json()["web_push_available"] is False
    # sending with no VAPID key is a harmless no-op
    with patch("notifier.get_push_subscriptions", return_value=[{"endpoint": "e"}]):
        notifier = env[1]
        notifier.WebPushNotifier().send("t", "b", "l")


def test_ac3_subscription_stored_only_in_secure_context(env, client):
    sub = {"endpoint": "https://push/x", "keys": {}}
    assert client.post("/api/notifications/push-subscription", json={"subscription": sub, "secure_context": False}).status_code == 400
    assert client.post("/api/notifications/push-subscription", json={"subscription": sub, "secure_context": True}).status_code == 200
    assert env[1].get_push_subscriptions() == [sub]


def test_ac4_ntfy_config_and_post_payload(env, client):
    r = client.put("/api/notifications/ntfy", json={"topic": "mytopic"})
    assert r.status_code == 200
    assert env[1].ntfy_url_from_settings() == "https://ntfy.sh/mytopic"
    client.put("/api/notifications/ntfy", json={"topic": "t2", "server": "https://n.example.com/"})
    assert env[1].ntfy_url_from_settings() == "https://n.example.com/t2"
    assert client.put("/api/notifications/ntfy", json={"topic": "a/b"}).status_code == 400
    assert client.put("/api/notifications/ntfy", json={"topic": "a", "server": "ftp://x"}).status_code == 400
    db, notifier, _ = env
    db.record_dispatch_event("ticket_failed", project="o/a", run_id="r1", ticket=7, step="coder", payload={})
    with patch("notifier.httpx.post") as post:
        notifier.process_new_events([notifier.NtfyNotifier()])
    assert post.call_args.args[0] == "https://n.example.com/t2"
    assert "#7" in post.call_args.kwargs["headers"]["Title"]


def test_ac5_toggles_default_on_persist_and_stop_notifications(env, client):
    assert client.get("/api/notifications/settings").json() == {
        "ticket_failed": True, "run_finished": True, "run_stalled": True, "sprint_awaiting_signoff": True}
    client.put("/api/notifications/settings", json={"run_finished": False, "sprint_awaiting_signoff": False})
    s = client.get("/api/notifications/settings").json()
    assert s["run_finished"] is False and s["ticket_failed"] is True
    db, notifier, _ = env
    _emit(db)
    n, post = _run(notifier)
    assert n == 2
    titles = {c.kwargs["headers"]["Title"] for c in post.call_args_list}
    assert titles == {"Ticket #7 failed", "Run stalled"}


def test_ac6_channel_status_and_test_send(env, client):
    assert client.get("/api/notifications/channel").json()["active"] == "none"
    r = client.post("/api/notifications/test", json={})
    assert r.json()["ok"] is False
    client.put("/api/notifications/ntfy", json={"topic": "abc"})
    assert client.get("/api/notifications/channel").json()["active"] == "ntfy"
    with patch("notifier.httpx.post", return_value=SimpleNamespace(status_code=200)) as post:
        r = client.post("/api/notifications/test", json={})
    assert r.json() == {"ok": True, "channel": "ntfy"}
    assert post.call_count == 1 and post.call_args.args[0] == "https://ntfy.sh/abc"
    with patch("notifier.httpx.post", return_value=SimpleNamespace(status_code=500)):
        assert client.post("/api/notifications/test", json={}).json()["ok"] is False


def test_ac6_active_web_push_when_secure_vapid_and_sub(env, client, monkeypatch):
    monkeypatch.setenv("COMMANDER_VAPID_PRIVATE_KEY", "priv")
    monkeypatch.setenv("COMMANDER_VAPID_PUBLIC_KEY", "pub")
    client.post("/api/notifications/push-subscription", json={"subscription": {"endpoint": "e1"}, "secure_context": True})
    st = client.get("/api/notifications/channel", params={"secure_context": "true"}).json()
    assert st["active"] == "web_push" and st["vapid_public_key"] == "pub"
    assert client.get("/api/notifications/channel").json()["web_push_available"] is False


def test_ac7_message_content_and_links(env):
    _, notifier, _ = env
    ev = {"project": "o/a", "ticket": 7, "run_id": "r1", "step": "coder", "payload": {}}
    t, b, link = notifier.build_message("ticket_failed", ev)
    assert "7" in t and link.endswith("/project/a/sprint-mgmt?view=run")  # the phone Run page (#3088)
    for kind in ("run_finished", "run_stalled", "sprint_awaiting_signoff"):
        t, b, link = notifier.build_message(kind, ev)
        assert t and b == "a" and link.endswith("/project/a/sprint-mgmt?view=run")


def test_ac8_delivery_failure_is_logged_not_raised_and_expired_removed(env, monkeypatch):
    db, notifier, _ = env
    # ntfy HTTP error does not block feed
    db.record_dispatch_event("ticket_failed", project="o/a", run_id="r1", ticket=7, step="c", payload={})
    with patch("notifier.httpx.post", side_effect=RuntimeError("down")):
        assert notifier.process_new_events([notifier.NtfyNotifier("http://x/t")]) == 1
    # expired web push subs removed
    monkeypatch.setenv("COMMANDER_VAPID_PRIVATE_KEY", "priv")
    notifier.register_push_subscription({"endpoint": "gone"}, True)
    notifier.register_push_subscription({"endpoint": "alive"}, True)
    pywebpush = _fake_pywebpush(monkeypatch)

    def fake(sub, *a, **k):
        if sub["endpoint"] == "gone":
            raise pywebpush.WebPushException("x", response=SimpleNamespace(status_code=410))
    pywebpush.webpush = fake
    if True:
        notifier.WebPushNotifier().send("t", "b", "l")
    assert [s["endpoint"] for s in notifier.get_push_subscriptions()] == ["alive"]


def test_ac8_non_gone_webpush_error_keeps_subscription(env, monkeypatch):
    _, notifier, _ = env
    monkeypatch.setenv("COMMANDER_VAPID_PRIVATE_KEY", "priv")
    notifier.register_push_subscription({"endpoint": "keep"}, True)
    pywebpush = _fake_pywebpush(monkeypatch)
    pywebpush.webpush = MagicMock(side_effect=pywebpush.WebPushException("x", response=SimpleNamespace(status_code=500)))
    if True:
        notifier.WebPushNotifier().send("t", "b", "l")
    assert len(notifier.get_push_subscriptions()) == 1
