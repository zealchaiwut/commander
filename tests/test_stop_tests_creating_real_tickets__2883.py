"""AC tests for #2883: guard against live gh issue mutations + CI check."""
import subprocess, sys
from pathlib import Path
from unittest.mock import patch
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import check_no_unmocked_ticket_create_in_tests as chk  # noqa: E402


@pytest.mark.parametrize("verb", ["create", "edit", "comment", "close"])
def test_guard_raises_on_gh_issue_mutation(verb):
    with pytest.raises(RuntimeError, match="test_guard_raises_on_gh_issue_mutation"):
        subprocess.run(["gh", "issue", verb, "1"], capture_output=True)


@pytest.mark.allow_gh_mutation
def test_opted_in_test_runs_with_double():
    with patch("subprocess.run") as run:
        run.return_value.returncode = 0
        subprocess.run(["gh", "issue", "create", "--title", "x"])
        assert run.called


def test_check_flags_unmocked_create(tmp_path):
    f = tmp_path / "test_x.py"
    f.write_text('import httpx\nc=httpx.Client()\nc.post("/api/tickets/create")\n')
    assert chk.violates(f)


def test_check_passes_mocked_create(tmp_path):
    f = tmp_path / "test_y.py"
    f.write_text('from fastapi.testclient import TestClient\nfrom unittest.mock import patch\n'
                 'client=TestClient(app)\nclient.post("/api/tickets/create")\n')
    assert not chk.violates(f)


def test_check_passes_on_repo():
    r = subprocess.run([sys.executable, str(REPO / "scripts/check_no_unmocked_ticket_create_in_tests.py")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_no_live_ticket_create_tests_remain():
    names, _ = chk._allowlist()
    assert not names, f"live ticket-creating tests still allowlisted: {sorted(names)}"
