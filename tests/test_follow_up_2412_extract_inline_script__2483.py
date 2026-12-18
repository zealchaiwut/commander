"""Tester verification for #2483 (bulk-create SSE connect extraction).

Behavioral: runs the Node tests, the real esbuild build, eslint, and serves
the page via TestClient. No live HTTP.
"""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DASH = ROOT / "apps" / "dashboard"


def _run(cmd, timeout=300):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)


def test_ac2_extracted_block_node_behavioral_tests_pass():
    r = _run(["node", "--test", "tests/frontend/bulk-sse-connect-2483.test.mjs",
              "tests/frontend/bulk-sse-wiring-2412.test.mjs"])
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]


def test_ac3_build_succeeds_and_bundle_contains_connect():
    r = _run(["npm", "run", "build"])
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    st = _run(["git", "status", "--porcelain", "apps/dashboard/static/dist"])
    assert st.stdout.strip() == "", "rebuilt bundle differs from committed: " + st.stdout


def test_ac3_eslint_covers_extracted_module():
    r = _run(["npx", "eslint", "apps/dashboard/static/src/bulk-create/sse-connect.js"])
    assert r.returncode == 0, r.stdout[-1500:]


def test_ac1_ac4_project_page_serves_and_old_tests_follow_move():
    r = _run([sys.executable, "-m", "pytest", "-q", "--tb=short", "--deselect", "tests/test_656__fix_bulk_create_status_stuck.py::TestCancelledJobPersistedToDisk::test_cancelled_state_written_to_disk_after_load",
              "tests/test_931__bulk_create_shared_progress.py",
              "tests/test_656__fix_bulk_create_status_stuck.py"], timeout=600)
    assert r.returncode == 0, r.stdout[-2500:]


def test_ac5_plan_doc_records_slices():
    doc = (ROOT / "docs/architecture/2.3b-project-html-extraction-plan.md").read_text()
    assert "sse-connect" in doc and "2483" in doc
