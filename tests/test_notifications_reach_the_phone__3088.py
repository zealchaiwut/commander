"""#3088: notifications reach the phone. In-process; httpx mocked; browser requests answered by page.route."""
from __future__ import annotations

import json
import mimetypes
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

_ROOT = Path(__file__).resolve().parent.parent
for _p in (_ROOT, _ROOT / "apps" / "dashboard", _ROOT / "services" / "sprint_manager"):
    sys.path.insert(0, str(_p))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")
STATIC = _ROOT / "apps/dashboard/static"
TS_HOST = "zeal-server.tail1234.ts.net"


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
    for k in ("COMMANDER_NTFY_URL", "COMMANDER_VAPID_PRIVATE_KEY", "COMMANDER_VAPID_PUBLIC_KEY", "COMMANDER_PUBLIC_URL"):
        monkeypatch.delenv(k, raising=False)
    import notifier
    monkeypatch.setattr(notifier, "_TS_CACHE", {})
    notifier.process_new_events([])
    return _db, notifier


@pytest.fixture
def client(env):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers import settings as rs
    app = FastAPI()
    app.include_router(rs.router)
    return TestClient(app)


def _fake_tailscale(monkeypatch, notifier):
    out = json.dumps({"Self": {"DNSName": TS_HOST + ".", "TailscaleIPs": ["100.64.0.9"]}})
    monkeypatch.setattr("shutil.which", lambda n: "/usr/bin/tailscale")
    monkeypatch.setattr("subprocess.run", lambda *a, **k: SimpleNamespace(stdout=out, returncode=0))


def _send_all(db, notifier):
    db.record_dispatch_event("ticket_failed", project="o/perf-coach", run_id="r1", ticket=7, step="coder",
                             payload={"detail": "Traceback secret ghp_TOKEN123 def foo(): pass", "sprint": "sprint-9"})
    db.record_dispatch_event("run_finished", project="o/perf-coach", run_id="r1", payload={"status": "failed", "sprint": "sprint-9"})
    db.record_dispatch_event("run_stopped", project="o/perf-coach", run_id="r1", payload={"stop_reason": "stalled", "sprint": "sprint-9"})
    db.record_dispatch_event("run_finished", project="o/perf-coach", run_id="r2", payload={"status": "done", "sprint": "sprint-9"})
    db.record_dispatch_event("run_interrupted", project="o/perf-coach", run_id="r3", payload={"sprint": "sprint-9"})
    with patch("notifier.httpx.post") as post:
        n = notifier.process_new_events([notifier.NtfyNotifier("http://ntfy.invalid/t")])
    return n, post


# AC1: ntfy setup from Settings, with Send test reporting success or the error
def test_ac1_ntfy_setup_and_send_test(client, env):
    r = client.put("/api/notifications/ntfy", json={"topic": "my-topic", "server": "https://ntfy.example.com"})
    assert r.status_code == 200 and r.json() == {"topic": "my-topic", "server": "https://ntfy.example.com"}
    assert client.get("/api/notifications/channel").json()["active"] == "ntfy"
    with patch("notifier.httpx.post", return_value=SimpleNamespace(status_code=200)) as post:
        res = client.post("/api/notifications/test", json={}).json()
    assert res["ok"] is True
    assert post.call_args.args[0] == "https://ntfy.example.com/my-topic"
    with patch("notifier.httpx.post", return_value=SimpleNamespace(status_code=403)):
        res = client.post("/api/notifications/test", json={}).json()
    assert res["ok"] is False and "403" in res["detail"]
    with patch("notifier.httpx.post", side_effect=RuntimeError("connection refused")):
        res = client.post("/api/notifications/test", json={}).json()
    assert res["ok"] is False and "connection refused" in res["detail"]


def test_ac1_bad_server_rejected_and_no_channel_test_reports_error(client):
    assert client.put("/api/notifications/ntfy", json={"topic": "t", "server": "ftp://x"}).status_code == 400
    res = client.post("/api/notifications/test", json={}).json()
    assert res["ok"] is False and res["channel"] == "none"


# AC2: messages for the four situations, each linking to the phone page
def test_ac2_four_situations_notify_with_phone_links(env, monkeypatch):
    db, notifier = env
    monkeypatch.setenv("COMMANDER_PUBLIC_URL", "http://phone.test:8000")
    n, post = _send_all(db, notifier)
    titles = [c.kwargs["headers"]["Title"] for c in post.call_args_list]
    assert "Ticket #7 failed" in titles
    assert "Sprint failed" in titles
    assert "Run stalled" in titles
    assert "Sprint waiting for sign-off" in titles
    assert "Server restarted, run interrupted" in titles
    for c in post.call_args_list:
        assert c.kwargs["headers"]["Click"] == "http://phone.test:8000/project/perf-coach/sprint-mgmt?view=run"


def test_ac2_restart_marks_interrupted_runs_and_emits_event(env, tmp_path):
    db, notifier = env
    import dispatch_runner
    d = dispatch_runner.runtime_dir(tmp_path)
    d.mkdir(parents=True, exist_ok=True)
    rec = {"run_id": "stale1", "status": "running", "repo": "o/perf-coach", "sprint_label": "sprint-9"}
    (d / "dispatch-stale1.json").write_text(json.dumps(rec))
    assert dispatch_runner.mark_stale_runs_interrupted(tmp_path) == 1
    evs = db.get_dispatch_events(0, None)
    assert any(e["type"] == "run_interrupted" and e["project"] == "o/perf-coach" for e in evs)
    with patch("notifier.httpx.post") as post:
        notifier.process_new_events([notifier.NtfyNotifier("http://ntfy.invalid/t")])
    assert any(c.kwargs["headers"]["Title"].startswith("Server restarted") for c in post.call_args_list)


# AC3: Tailscale address, not localhost
def test_ac3_links_use_tailscale_address(env, monkeypatch):
    db, notifier = env
    _fake_tailscale(monkeypatch, notifier)
    n, post = _send_all(db, notifier)
    assert post.call_count >= 5
    for c in post.call_args_list:
        click = c.kwargs["headers"]["Click"]
        assert click.startswith(f"http://{TS_HOST}:8000/")
        assert "localhost" not in click and "127.0.0.1" not in click


def test_ac3_autopilot_link_uses_tailscale(env, monkeypatch):
    _, notifier = env
    _fake_tailscale(monkeypatch, notifier)
    import autopilot_runner
    assert autopilot_runner._run_link({"autopilot_id": "ap1"}) == f"http://{TS_HOST}:8000/autopilot/ap1"


# AC4: text holds project, sprint and ticket number only
def test_ac4_message_text_has_no_code_logs_or_tokens(env, monkeypatch):
    db, notifier = env
    monkeypatch.setenv("COMMANDER_PUBLIC_URL", "http://phone.test:8000")
    n, post = _send_all(db, notifier)
    for c in post.call_args_list:
        text = c.kwargs["headers"]["Title"] + c.kwargs["content"].decode()
        for leak in ("Traceback", "ghp_", "TOKEN123", "def foo", "boom", "coder"):
            assert leak not in text
    failed = [c for c in post.call_args_list if c.kwargs["headers"]["Title"] == "Ticket #7 failed"][0]
    assert failed.kwargs["content"].decode() == "perf-coach · sprint-9"


# AC5: warning on Settings and Now while no channel is set
def test_ac5_channel_none_until_configured(client):
    assert client.get("/api/notifications/channel").json()["active"] == "none"
    client.put("/api/notifications/ntfy", json={"topic": "t"})
    assert client.get("/api/notifications/channel").json()["active"] == "ntfy"


sync_api = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error:
            import glob
            exes = sorted(glob.glob(str(Path.home() / "Library/Caches/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell")))
            if not exes:
                pytest.skip("no chromium available")
            b = p.chromium.launch(executable_path=exes[-1])
        yield b
        b.close()


def _open(browser, path, html, active):
    page = browser.new_page(viewport={"width": 390, "height": 800}, has_touch=True)

    def handle(route):
        url = route.request.url
        if not url.startswith("http://app.test"):
            return route.abort()
        p = url.split("http://app.test", 1)[1]
        name = p.split("?")[0]
        if name.startswith("/static/"):
            f = STATIC / name[len("/static/"):]
            if not f.is_file():
                return route.fulfill(status=404)
            return route.fulfill(body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0] or "text/plain")
        if name.startswith("/project/") or name == "/":
            return route.fulfill(body=(STATIC / html).read_text(), content_type="text/html")
        if name == "/api/notifications/channel":
            return route.fulfill(body=json.dumps({"active": active, "web_push_available": False, "ntfy": {"topic": "", "server": ""}}),
                                 content_type="application/json")
        if name == "/api/projects":
            return route.fulfill(body=json.dumps({"projects": [{"repo": "o/perf-coach", "name": "Perf Coach"}]}), content_type="application/json")
        return route.fulfill(body="{}", content_type="application/json")

    page.route("**/*", handle)
    page.goto("http://app.test" + path, wait_until="domcontentloaded")
    return page


PROBE = """(sel) => {
  const el = document.querySelector(sel);
  if (!el) return {found: false};
  const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
  return {found: true, w: r.width, h: r.height, display: cs.display, vis: cs.visibility, hidden: el.hidden};
}"""


def _wait_visible(page, sel, expect_visible, tries=40):
    info = None
    for _ in range(tries):
        info = page.evaluate(PROBE, sel)
        vis = info.get("found") and info["display"] != "none" and info["vis"] != "hidden" and info["w"] > 0 and info["h"] > 0
        if bool(vis) == expect_visible and (info.get("found") or not expect_visible):
            return info
        page.wait_for_timeout(100)
    return info


def test_ac5_now_shows_warning_when_no_channel(browser):
    page = _open(browser, "/", "overview.html", "none")
    info = _wait_visible(page, '[data-ref="m.notif-warning"]', True)
    assert info["found"] and info["display"] != "none" and info["w"] > 100 and info["h"] >= 44, info
    assert "notification channel" in page.inner_text('[data-ref="m.notif-warning"]').lower()
    page.close()


def test_ac5_now_hides_warning_when_channel_set(browser):
    page = _open(browser, "/", "overview.html", "ntfy")
    page.wait_for_selector('[data-ref="m.notif-warning"]', state="attached")
    info = _wait_visible(page, '[data-ref="m.notif-warning"]', False)
    assert info["found"] and (info["display"] == "none" or info["h"] == 0), info
    page.close()


@pytest.mark.parametrize("active,visible", [("none", True), ("ntfy", False)])
def test_ac5_settings_warning_visibility(browser, active, visible):
    page = _open(browser, "/project/perf-coach/settings", "project.html", active)
    page.set_viewport_size({"width": 1440, "height": 900})  # Settings is a desktop pane
    page.evaluate("openGlobalSettingsPage()")
    page.wait_for_function("document.getElementById('notif-channel') && !document.getElementById('notif-channel').textContent.includes('checking')", timeout=8000)
    info = page.evaluate(PROBE, "#notif-warning")
    shown = info["display"] != "none" and info["w"] > 0 and info["h"] > 0
    assert shown == visible, info
    page.close()


def test_ac3_tailscale_is_started_by_its_real_path(env, monkeypatch, tmp_path):
    """The macOS app binary crashes when it is started through a symlink."""
    _, notifier, _ = (*env, None)
    real = tmp_path / "Tailscale"
    real.write_text("#!/bin/sh\ncase \"$0\" in */Tailscale) echo '{\"Self\": {\"DNSName\": \"" + TS_HOST + ".\"}}';; *) exit 132;; esac\n".replace('" + TS_HOST + "', TS_HOST))
    real.chmod(0o755)
    link = tmp_path / "tailscale-link"
    link.symlink_to(real)
    monkeypatch.setattr("shutil.which", lambda n: str(link))
    assert notifier._base_url() == f"http://{TS_HOST}:8000"
