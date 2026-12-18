"""Issue #2271 — dead _histNextChildLabel/_smgmtNextChildLabel helpers removed.

Behavioural checks: the served project page and a freshly built bundle must
no longer define/expose the helpers, the bundle must still build, and the
live helper _nextSprintSublabel must remain available.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_DIR = REPO_ROOT / "apps" / "dashboard"
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(DASHBOARD_DIR))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")
os.environ.setdefault("COMMANDER_DISABLE_NEON", "1")

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402

DEAD = ("_histNextChildLabel", "_smgmtNextChildLabel")


@pytest.fixture(scope="module")
def page():
    r = TestClient(server.app, raise_server_exceptions=False).get("/project/commander/sprint-mgmt")
    assert r.status_code == 200
    return r.text


@pytest.fixture(scope="module")
def bundle(tmp_path_factory):
    esbuild = REPO_ROOT / "node_modules" / ".bin" / "esbuild"
    if not esbuild.exists() and not shutil.which("esbuild"):
        pytest.skip("esbuild unavailable")
    out = tmp_path_factory.mktemp("bundle") / "bundle.js"
    p = subprocess.run(
        [str(esbuild), str(DASHBOARD_DIR / "static/src/index.js"), "--bundle",
         "--format=iife", f"--outfile={out}"],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )
    assert p.returncode == 0, p.stderr
    return out.read_text()


@pytest.mark.parametrize("name", DEAD)
def test_served_page_has_no_dead_helper(page, name):
    assert name not in page


@pytest.mark.parametrize("name", DEAD)
def test_built_bundle_has_no_dead_helper(bundle, name):
    assert name not in bundle


def test_live_sublabel_helper_still_present(page):
    assert "function _nextSprintSublabel" in page
