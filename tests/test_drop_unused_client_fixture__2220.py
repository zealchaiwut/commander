"""#2220: unused client fixture removed; module collects/passes with UAT_BASE_URL unset."""
import importlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
MOD = "tests/test_conftest_1760_guard_comment__2189.py"


def test_module_has_no_client_fixture_and_imports_without_env(monkeypatch):
    monkeypatch.delenv("UAT_BASE_URL", raising=False)
    monkeypatch.delenv("UAT_PORT", raising=False)
    sys.path.insert(0, str(ROOT / "tests"))
    try:
        mod = importlib.import_module("test_conftest_1760_guard_comment__2189")
    finally:
        sys.path.pop(0)
    assert not hasattr(mod, "client")
    assert not hasattr(mod, "httpx")


def test_module_passes_with_uat_env_unset():
    env = {k: v for k, v in os.environ.items() if k not in ("UAT_BASE_URL", "UAT_PORT")}
    r = subprocess.run([sys.executable, "-m", "pytest", MOD, "-q"], cwd=ROOT, env=env,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "3 passed" in r.stdout
