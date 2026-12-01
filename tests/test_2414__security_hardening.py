"""Issue #2414 — TrustedHost, gh token redaction, deploy-action hardening.

No live HTTP: TestClient(srv.app) is used WITHOUT a ``with`` block.
"""
import shlex
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))

from fastapi.testclient import TestClient  # noqa: E402

import server as srv  # noqa: E402
from routers import gh_auth_service as gas  # noqa: E402
from services.sprint_manager import deploy_actions as da  # noqa: E402

_FAKE_TOKEN = "ghp_" + "A1b2C3d4E5f6G7h8I9j0"


def _client():
    return TestClient(srv.app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    "host",
    ["localhost:8001", "127.0.0.1:8001", "100.103.104.41:8001", "100.103.104.41", "box.tail1234.ts.net"],
)
def test_legit_hosts_accepted(host):
    r = _client().get("/api/health", headers={"Host": host})
    assert r.status_code != 400, r.text


@pytest.mark.parametrize("host", ["evil.example.com", "evil.example.com:8001", "localhost.evil.com"])
def test_spoofed_host_rejected(host):
    r = _client().get("/api/health", headers={"Host": host})
    assert r.status_code == 400


def test_extra_allowed_host_env(monkeypatch):
    from starlette.applications import Starlette
    from trusted_hosts import CommanderTrustedHostMiddleware, allowed_hosts

    monkeypatch.setenv("COMMANDER_ALLOWED_HOSTS", "dash.example.org")
    app = Starlette()
    app.add_middleware(CommanderTrustedHostMiddleware, allowed_hosts=allowed_hosts())
    c = TestClient(app)
    assert c.get("/", headers={"Host": "dash.example.org"}).status_code == 404
    assert c.get("/", headers={"Host": "other.example.org"}).status_code == 400


def _fake_run(returncode, stdout="", stderr=""):
    def _run(*a, **k):
        return subprocess.CompletedProcess(a[0], returncode, stdout, stderr)

    return _run


def test_bad_token_login_error_has_no_token_material():
    stderr = f"error validating token {_FAKE_TOKEN}: Authorization: token {_FAKE_TOKEN} bad credentials"
    gas._job = None
    with patch.object(gas.subprocess, "run", _fake_run(1, "", stderr)):
        body = gas.login_with_token(_FAKE_TOKEN)
    assert body["ok"] is False
    assert _FAKE_TOKEN not in repr(body)
    assert "[REDACTED]" in body["error"]
    gas._job = None


def test_redact_secrets_variants():
    out = gas.redact_secrets(
        f"x github_pat_{'a' * 30} Authorization: Bearer abc123 token=zzz999 {_FAKE_TOKEN}"
    )
    assert "github_pat_" not in out and "abc123" not in out and "zzz999" not in out
    assert _FAKE_TOKEN not in out
    assert gas.redact_secrets("opaque-secret-value", "opaque-secret-value") == "[REDACTED]"
    assert gas.redact_secrets("plain text") == "plain text"


@pytest.mark.parametrize("bad", ["--upload-pack=touch /tmp/x", "-x", "a b", "main;rm -rf /", ""])
def test_unsafe_branch_rejected(bad):
    if bad == "main;rm -rf /":
        bad = "main\nrm"
    with pytest.raises(da.DeployActionError):
        da.build_checkout_command(bad)
    with pytest.raises(da.DeployActionError):
        da.build_pull_command(bad)
    with pytest.raises(da.DeployActionError):
        da.require_deploy_target({"working_dir": "/tmp", "branch": bad or " "})


def test_normal_branch_commands_unchanged():
    assert da.build_checkout_command("feature/1-x") == ["git", "checkout", "feature/1-x"]
    assert da.build_reset_hard_command("develop") == ["git", "reset", "--hard", "origin/develop"]


def test_self_restart_command_is_shell_escaped():
    evil = "com.x; touch /tmp/pwn #"
    cmd = da.build_self_restart_command(evil, uid=501)
    assert cmd[:2] == ["sh", "-c"]
    # Re-parse the shell string: the label must remain one single token.
    toks = shlex.split(cmd[2].split("; ", 1)[1])
    assert toks == ["launchctl", "kickstart", "-k", f"gui/501/{evil}"]


def test_branch_mismatch_hint_quotes_values():
    msg = da.branch_mismatch_error("main", "x; rm -rf ~", "/tmp/a b")
    assert "'x; rm -rf ~'" in msg and "'/tmp/a b'" in msg


def test_config_writes_refuse_remote_without_token(monkeypatch):
    monkeypatch.delenv("COMMANDER_API_TOKEN", raising=False)
    c = TestClient(srv.app, raise_server_exceptions=False, client=("203.0.113.9", 5000))
    for method, path in (
        ("put", "/api/projects/commander/deploy-config"),
        ("put", "/api/projects/commander/environments"),
        ("put", "/api/projects/commander/environments/uat/env-vars"),
    ):
        r = getattr(c, method)(path, json={})
        assert r.status_code == 403, (path, r.status_code)


def test_config_writes_need_bearer_when_token_set(monkeypatch):
    monkeypatch.setenv("COMMANDER_API_TOKEN", "s3cret-token")
    c = TestClient(srv.app, raise_server_exceptions=False, client=("203.0.113.9", 5000))
    r = c.put("/api/projects/commander/deploy-config", json={})
    assert r.status_code == 401
    r = c.put(
        "/api/projects/commander/deploy-config",
        json={},
        headers={"Authorization": "Bearer s3cret-token"},
    )
    assert r.status_code not in (401, 403)
