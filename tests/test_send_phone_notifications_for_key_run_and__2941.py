"""Phone notifications (issue #2941). In-process, temp SQLite, httpx mocked: no live HTTP."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_ROOT = Path(__file__).resolve().parent.parent
for _p in (_ROOT, _ROOT / "apps" / "dashboard", _ROOT / "services" / "sprint_manager"):
    sys.path.insert(0, str(_p))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")

from fastapi.testclient import TestClient  # noqa: E402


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
    monkeypatch.setenv("COMMANDER_NTFY_URL", "http://ntfy.invalid/topic")
    import notifier
    notifier.process_new_events([])  # initialise cursor at "now"
    return _db, notifier, store


def _emit_all(db):
    db.record_dispatch_event("ticket_failed", project="o/a", run_id="r1", ticket=7, step="coder",
                             payload={"detail": "boom"})
    db.record_dispatch_event("run_stopped", project="o/a", run_id="r1", payload={"stop_reason": "stalled"})
    db.record_dispatch_event("run_finished", project="o/a", run_id="r1", payload={"status": "done"})
    db.record_dispatch_event("step_started", project="o/a", run_id="r1", ticket=7, step="coder")


def test_noop_when_unset(env, monkeypatch):
    db, notifier, _ = env
    for val in (None, ""):
        if val is None:
            monkeypatch.delenv("COMMANDER_NTFY_URL", raising=False)
        else:
            monkeypatch.setenv("COMMANDER_NTFY_URL", val)
        with patch("notifier.httpx.post") as post:
            notifier.NtfyNotifier().send("t", "b", "http://x")
            post.assert_not_called()


def test_one_post_per_enabled_event_with_title_body_link(env):
    db, notifier, _ = env
    _emit_all(db)
    with patch("notifier.httpx.post") as post:
        n = notifier.process_new_events([notifier.NtfyNotifier()])
    # ticket_failed, run_stalled, run_finished, sprint_awaiting_signoff; step_started ignored
    assert n == 4 and post.call_count == 4
    titles = {c.kwargs["headers"]["Title"] for c in post.call_args_list}
    assert titles == {"Ticket #7 failed", "Run stalled", "Run finished", "Sprint waiting for sign-off"}
    for c in post.call_args_list:
        assert c.args[0] == "http://ntfy.invalid/topic"
        assert c.kwargs["content"] and c.kwargs["headers"]["Click"].startswith("http")
    failed = [c for c in post.call_args_list if c.kwargs["headers"]["Title"] == "Ticket #7 failed"][0]
    assert failed.kwargs["headers"]["Click"].endswith("/project/a/sprint-mgmt?view=run")


def test_reads_existing_feed_no_new_loop(env):
    """Hook runs on the shared snapshot_cache refresh; no thread of its own."""
    db, notifier, _ = env
    import snapshot_cache
    snapshot_cache.add_tick_hook(notifier.tick)
    calls = []
    snapshot_cache.add_tick_hook(lambda: calls.append(1))
    snapshot_cache.refresh_all()
    assert calls == [1]
    snapshot_cache._tick_hooks[:] = [h for h in snapshot_cache._tick_hooks if h is not notifier.tick and h not in calls]


def test_disabled_type_sends_nothing(env):
    db, notifier, _ = env
    notifier.put_settings({"run_finished": False})
    _emit_all(db)
    with patch("notifier.httpx.post") as post:
        notifier.process_new_events([notifier.NtfyNotifier()])
    titles = {c.kwargs["headers"]["Title"] for c in post.call_args_list}
    assert "Run finished" not in titles and len(titles) == 3


def test_dedupe_across_repoll_and_restart(env):
    db, notifier, _ = env
    _emit_all(db)
    with patch("notifier.httpx.post") as post:
        notifier.process_new_events([notifier.NtfyNotifier()])
        notifier.process_new_events([notifier.NtfyNotifier()])
        assert post.call_count == 4
        # simulated restart: cursor lost, dedupe table must still hold
        with db.get_conn() as c:
            c.execute("UPDATE notifier_state SET v=0 WHERE k='cursor'")
            c.commit()
        notifier.process_new_events([notifier.NtfyNotifier()])
        assert post.call_count == 4


def test_ntfy_failure_logged_not_raised(env, caplog):
    db, notifier, _ = env
    _emit_all(db)
    with patch("notifier.httpx.post", side_effect=RuntimeError("down")):
        n = notifier.process_new_events([notifier.NtfyNotifier()])
    assert n == 4
    assert any("ntfy" in r.message for r in caplog.records)
    # tick never raises either
    with patch("notifier.process_new_events", side_effect=RuntimeError("x")):
        notifier.tick()


def test_settings_api_four_toggles_persist_defaults_on(env):
    _, notifier, _ = env
    import server
    c = TestClient(server.app)
    r = c.get("/api/notifications/settings").json()
    assert r == {t: True for t in notifier.EVENT_TYPES} and len(r) == 4
    c.put("/api/notifications/settings", json={"run_stalled": False})
    r = c.get("/api/notifications/settings").json()
    assert r["run_stalled"] is False
    assert [k for k, v in r.items() if v] and sum(r.values()) == 3


def test_web_push_gate(env):
    _, notifier, store = env
    assert not any(isinstance(c, notifier.WebPushNotifier) for c in notifier.build_channels(False))
    assert any(isinstance(c, notifier.WebPushNotifier) for c in notifier.build_channels(True))
    import server
    c = TestClient(server.app)
    r = c.post("/api/notifications/push-subscription",
               json={"subscription": {"endpoint": "e"}, "secure_context": False})
    assert r.status_code == 400
    r = c.post("/api/notifications/push-subscription",
               json={"subscription": {"endpoint": "e"}, "secure_context": True})
    assert r.status_code == 200
