"""Issue #2948 — /api/health backup.offbox flag; tag_release.sh behaviour."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from fastapi.testclient import TestClient  # noqa: E402

import server as srv  # noqa: E402


def _health():
    srv._health_cache = None
    r = TestClient(srv.app, raise_server_exceptions=False).get("/api/health")
    assert r.status_code == 200
    return r.json()


def test_offbox_false_with_warning_when_unset(monkeypatch):
    monkeypatch.delenv("COMMANDER_BACKUP_REPO", raising=False)
    b = _health()["backup"]
    assert b["offbox"] is False
    assert "COMMANDER_BACKUP_REPO" in b["warning"]


def test_offbox_true_when_set(monkeypatch):
    monkeypatch.setenv("COMMANDER_BACKUP_REPO", "git@example.com:x/backups.git")
    b = _health()["backup"]
    assert b["offbox"] is True
    assert "warning" not in b


def test_offbox_uses_backup_module(monkeypatch):
    import backup
    monkeypatch.setattr(backup, "off_box_backup_configured", lambda: True)
    assert _health()["backup"]["offbox"] is True


def test_offbox_reported_on_cached_response(monkeypatch):
    monkeypatch.delenv("COMMANDER_BACKUP_REPO", raising=False)
    _health()  # populate cache
    monkeypatch.setenv("COMMANDER_BACKUP_REPO", "x")
    r = TestClient(srv.app, raise_server_exceptions=False).get("/api/health")
    assert r.json()["backup"]["offbox"] is True


def test_tag_release_tags_head_once(tmp_path):
    repo = tmp_path / "prd"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t", "PATH": "/usr/bin:/bin:/usr/local/bin", "HOME": str(tmp_path)}
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "--allow-empty", "-m", "c"], check=True, env=env)
    script = str(ROOT / "scripts" / "tag_release.sh")
    out = subprocess.run(["bash", script, str(repo)], capture_output=True, text=True, env=env)
    assert out.returncode == 0
    tags = subprocess.run(["git", "-C", str(repo), "tag", "--list", "prd-*"], capture_output=True, text=True).stdout.split()
    assert len(tags) == 1
    out2 = subprocess.run(["bash", script, str(repo)], capture_output=True, text=True, env=env)
    assert out2.returncode == 0 and "already tagged" in out2.stdout
    tags2 = subprocess.run(["git", "-C", str(repo), "tag", "--list", "prd-*"], capture_output=True, text=True).stdout.split()
    assert tags2 == tags
