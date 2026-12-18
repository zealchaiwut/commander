"""Verification of #2482: live-HTTP allowlist shrink + ratchet (behavioural)."""
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

import check_no_live_http_in_tests as chk  # noqa: E402

TESTS = ROOT / "tests"


def test_ac1_remaining_allowlisted_files_run_only_in_nightly_job():
    # Marker is applied by root conftest to allowlisted files; the merge gate excludes it.
    wf = (ROOT / ".github/workflows/pytest-nightly.yml").read_text()
    assert "-m live_http" in wf
    ini = (ROOT / "pytest.ini").read_text()
    assert "live_http" in ini
    allowed = chk._load_allowlist(TESTS)
    assert allowed and all(any(TESTS.rglob(n)) for n in allowed)


def test_ac2_converted_files_no_longer_live_and_deleted_routes_stay_gone():
    # The checker passes across the whole tree, so converted files have no live calls.
    assert chk.run_check(TESTS) == 0
    from fastapi.testclient import TestClient
    import server as srv
    c = TestClient(srv.app)
    assert c.get("/api/docs-freshness").status_code == 404


def test_ac3_allowlist_shrank_and_ratchet_rejects_growth(tmp_path):
    allowed = chk._load_allowlist(TESTS)
    assert len(allowed) < 41
    assert chk._load_ceiling(TESTS) == len(allowed)
    (tmp_path / "a.py").write_text("x=1\n")
    (tmp_path / "b.py").write_text("x=1\n")
    (tmp_path / ".live-http-allowlist").write_text("# max-entries: 1\na.py\nb.py\n")
    assert chk.run_check(tmp_path) == 1
    (tmp_path / ".live-http-allowlist").write_text("# max-entries: 2\na.py\nb.py\n")
    assert chk.run_check(tmp_path) == 0


def test_ac3_checker_cli_exits_zero():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/check_no_live_http_in_tests.py")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_ac4_nightly_workflow_dispatchable_with_live_http_job():
    wf = yaml.safe_load((ROOT / ".github/workflows/pytest-nightly.yml").read_text())
    triggers = wf.get("on", wf.get(True))
    assert "workflow_dispatch" in triggers
    assert "live-http" in wf["jobs"]
