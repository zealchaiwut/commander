"""#3114 — settings gist backup. Fake gh via patched subprocess.run; no real gist."""
from __future__ import annotations

import importlib.util
import json
import logging
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "sm_backup_3114", REPO / "services" / "sprint_manager" / "backup.py")
bk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bk)


class FakeGh:
    def __init__(self, create_out="https://gist.github.com/u/abc123\n", view_fail=None):
        self.calls = []
        self.uploaded = {}
        self.create_out = create_out
        self.view_fail = view_fail

    def __call__(self, cmd, **kw):
        assert cmd[0] == "gh", cmd
        self.calls.append(list(cmd))
        sub = cmd[1:3]
        if sub == ["gist", "create"]:
            for p in cmd:
                if p.startswith("/") and Path(p).exists():
                    self.uploaded[Path(p).name] = Path(p).read_text()
            return subprocess.CompletedProcess(cmd, 0, self.create_out, "")
        if sub == ["gist", "view"]:
            if self.view_fail:
                raise subprocess.CalledProcessError(1, cmd, "", self.view_fail)
            return subprocess.CompletedProcess(cmd, 0, "MANIFEST.json\ndashboard.env\n", "")
        if sub == ["gist", "edit"]:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        raise AssertionError(f"unexpected gh call {cmd}")

    def verbs(self):
        return [c[2] for c in self.calls]


@pytest.fixture
def gh(monkeypatch):
    f = FakeGh()
    monkeypatch.setattr(bk.subprocess, "run", f)
    return f


@pytest.fixture
def envfile(tmp_path):
    p = tmp_path / ".env"
    p.write_text("GITHUB_TOKEN=ghp_supersecret\nCOMMANDER_API_TOKEN=abc\nPLAIN=ok\nMY_KEY=zzz\n")
    return p


@pytest.mark.parametrize("blank", ["", "   ", None])
def test_blank_gist_id_creates_new(gh, envfile, blank):
    assert bk.backup_config_to_gist([envfile], gist_id=blank) == "abc123"
    assert "create" in gh.verbs() and "edit" not in gh.verbs()


def test_run_backup_blank_id_saves_new_id(gh, envfile, tmp_path, monkeypatch):
    cfg = tmp_path / "backup_config.json"
    cfg.write_text(json.dumps({"gist_id": ""}))
    monkeypatch.setattr(bk, "_BACKUP_CONFIG_FILE", cfg)
    monkeypatch.setattr(bk, "_collect_config_files", lambda: [envfile])
    monkeypatch.delenv("COMMANDER_BACKUP_REPO", raising=False)
    bk.run_backup()
    assert json.loads(cfg.read_text())["gist_id"] == "abc123"
    assert "edit" not in gh.verbs()


@pytest.mark.parametrize("out", ["", "  \n"])
def test_empty_create_answer_is_error(monkeypatch, envfile, out):
    monkeypatch.setattr(bk.subprocess, "run", FakeGh(create_out=out))
    with pytest.raises(RuntimeError):
        bk.backup_config_to_gist([envfile], gist_id=None)


def test_empty_create_answer_not_saved(monkeypatch, envfile, tmp_path):
    cfg = tmp_path / "backup_config.json"
    monkeypatch.setattr(bk, "_BACKUP_CONFIG_FILE", cfg)
    monkeypatch.setattr(bk, "_collect_config_files", lambda: [envfile])
    monkeypatch.setattr(bk.subprocess, "run", FakeGh(create_out=""))
    monkeypatch.delenv("COMMANDER_BACKUP_REPO", raising=False)
    bk.run_backup()
    assert not json.loads(cfg.read_text()).get("gist_id")


def test_create_flags_valid_and_secret(gh, envfile):
    bk.backup_config_to_gist([envfile], gist_id=None)
    cmd = next(c for c in gh.calls if c[2] == "create")
    assert "--public" not in cmd and "-p" not in cmd
    assert "--private" not in cmd  # not a valid flag for `gh gist create`
    assert "--desc" in cmd


def test_stale_id_clear_error_no_create(monkeypatch, envfile):
    f = FakeGh(view_fail="HTTP 404: Not Found")
    monkeypatch.setattr(bk.subprocess, "run", f)
    with pytest.raises(bk.GistMissingError, match="no longer exists"):
        bk.backup_config_to_gist([envfile], gist_id="deadbeef")
    assert "create" not in f.verbs()


def test_stale_id_never_creates_across_runs(monkeypatch, envfile, tmp_path):
    cfg = tmp_path / "backup_config.json"
    cfg.write_text(json.dumps({"gist_id": "deadbeef"}))
    monkeypatch.setattr(bk, "_BACKUP_CONFIG_FILE", cfg)
    monkeypatch.setattr(bk, "_collect_config_files", lambda: [envfile])
    monkeypatch.delenv("COMMANDER_BACKUP_REPO", raising=False)
    f = FakeGh(view_fail="HTTP 404: Not Found")
    monkeypatch.setattr(bk.subprocess, "run", f)
    for _ in range(3):
        bk.run_backup()
    assert "create" not in f.verbs()
    assert json.loads(cfg.read_text())["gist_id"] == "deadbeef"


def test_existing_id_updates_same_gist(gh, envfile):
    assert bk.backup_config_to_gist([envfile], gist_id="abc123") == "abc123"
    assert "create" not in gh.verbs()
    assert all(c[3] == "abc123" for c in gh.calls if c[2] == "edit")
    assert "edit" in gh.verbs()


def test_error_logged_once_then_daily_and_status(monkeypatch, envfile, tmp_path, caplog):
    cfg = tmp_path / "backup_config.json"
    cfg.write_text("{}")
    monkeypatch.setattr(bk, "_BACKUP_CONFIG_FILE", cfg)
    monkeypatch.setattr(bk, "_collect_config_files", lambda: [envfile])
    monkeypatch.delenv("COMMANDER_BACKUP_REPO", raising=False)
    monkeypatch.setattr(bk.subprocess, "run", FakeGh(create_out=""))
    caplog.set_level(logging.ERROR)
    for _ in range(4):
        bk.run_backup()
    errs = [r for r in caplog.records if "backup: failed" in r.getMessage()]
    assert len(errs) == 1
    st = bk.get_backup_status()
    assert st["last_error"] and st["last_error_at"]
    # a day later -> logged again
    c = json.loads(cfg.read_text())
    c["last_error_at"] = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat()
    cfg.write_text(json.dumps(c))
    bk.run_backup()
    errs = [r for r in caplog.records if "backup: failed" in r.getMessage()]
    assert len(errs) == 2


def test_status_endpoint_exposes_error_time(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import sys
    sys.path.insert(0, str(REPO / "apps" / "dashboard"))
    from routers import backup_service
    monkeypatch.setattr(backup_service, "BACKUP_AVAILABLE", True)
    fake = type("M", (), {"get_backup_status": staticmethod(
        lambda: {"last_error": "boom", "last_error_at": "2026-01-01T00:00:00+00:00"})})
    monkeypatch.setattr(backup_service, "_backup_module", fake)
    from routers import backup as backup_router
    app = FastAPI(); app.include_router(backup_router.router)
    d = TestClient(app).get("/api/backup/status").json()
    assert d["last_error"] == "boom" and d["last_error_at"].startswith("2026")


def test_dashboard_env_secrets_removed_before_upload(gh, envfile):
    bk.backup_config_to_gist([envfile], gist_id=None)
    body = gh.uploaded["dashboard.env"]
    assert "ghp_supersecret" not in body and "zzz" not in body
    assert "GITHUB_TOKEN=REDACTED" in body and "PLAIN=ok" in body
