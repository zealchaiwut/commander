"""Issue #3071 AC tests. In-process, no live HTTP, no real GitHub/DB."""
import asyncio
import json
import subprocess
import sys
import textwrap
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from services.sprint_manager import estimate_queue as eq  # noqa: E402


@pytest.fixture
def qdir(tmp_path, monkeypatch):
    monkeypatch.setattr(eq, "queue_path", lambda: tmp_path / "estimate-queue.json")
    return tmp_path


def _script(tmp_path, body):
    p = tmp_path / "fake_estimator.py"
    p.write_text(textwrap.dedent(body))
    return [sys.executable, str(p)]


# AC1: slot wait time does not count towards the timeout
def test_ac1_slot_wait_not_counted(tmp_path):
    cmd = _script(tmp_path, """
        import sys, time
        sys.stderr.write("[estimator-slot] waiting\\n"); sys.stderr.flush()
        time.sleep(3.5)
        sys.stderr.write("[estimator-slot] acquired\\n"); sys.stderr.flush()
        time.sleep(0.3)
        print("done")
    """)
    rc, out, err, timed_out = asyncio.run(eq.run_estimator_subprocess(cmd, timeout_s=2.0))
    assert (rc, timed_out) == (0, False)
    assert "done" in out
    assert "[estimator-slot]" not in err


def test_ac1_real_running_time_still_times_out(tmp_path):
    cmd = _script(tmp_path, "import time; time.sleep(30)")
    rc, _o, _e, timed_out = asyncio.run(eq.run_estimator_subprocess(cmd, timeout_s=1.5))
    assert timed_out is True


# AC2: failures queued, retried up to 3 times, persisted
def test_ac2_failure_queues_and_persists(qdir):
    e = eq.record_failure(7, "o/r", "boom")
    assert e["retry_queued"] and e["attempts"] == 1
    assert json.loads((qdir / "estimate-queue.json").read_text())  # on disk = survives restart
    assert [x["issue"] for x in eq.pending()] == [7]


def test_ac2_gives_up_after_three(qdir):
    for _ in range(3):
        e = eq.record_failure(7, "o/r", "boom")
    assert e["attempts"] == 3 and not e["retry_queued"]
    assert eq.pending() == []


def test_ac2_retry_runs_when_slot_free_and_clears_on_success(qdir, tmp_path):
    eq.record_failure(9, "o/r", "boom")
    cmd = _script(tmp_path, "print('ok')")
    done = []
    with patch.object(eq, "slot_free", return_value=True):
        n = asyncio.run(eq.retry_once(lambda i, r: cmd, lambda i, r: done.append(i)))
    assert n == 1 and done == [9] and eq.get_entry(9, "o/r") is None


def test_ac2_no_retry_while_slots_full(qdir, tmp_path):
    eq.record_failure(9, "o/r", "boom")
    with patch.object(eq, "slot_free", return_value=False):
        n = asyncio.run(eq.retry_once(lambda i, r: ["false"]))
    assert n == 0 and eq.get_entry(9, "o/r")["attempts"] == 1


def test_ac2_failed_retry_counts_attempt(qdir, tmp_path):
    eq.record_failure(9, "o/r", "boom")
    cmd = _script(tmp_path, "import sys; sys.stderr.write('bad'); sys.exit(1)")
    with patch.object(eq, "slot_free", return_value=True):
        asyncio.run(eq.retry_once(lambda i, r: cmd))
    e = eq.get_entry(9, "o/r")
    assert e["attempts"] == 2 and "bad" in e["reason"]


def test_ac2_queue_survives_restart(qdir):
    eq.record_failure(4, "o/r", "x")
    import importlib
    importlib.reload(eq)  # simulated process restart: only the file remains
    with patch.object(eq, "queue_path", lambda: qdir / "estimate-queue.json"):
        assert [e["issue"] for e in eq.pending()] == [4]


# AC3: waiting message
def test_ac3_waiting_message_when_all_slots_held():
    from routers import sprint_preflight as sp
    snap = {"provider": "ica", "cap": 2, "in_use": [{}, {}], "waiting": 1}
    with patch.object(sp._llm_slots, "snapshot", return_value=snap):
        assert sp._slot_wait_message() == "Waiting for a free ICA slot (2 of 2 in use)"
    snap["in_use"] = [{}]
    with patch.object(sp._llm_slots, "snapshot", return_value=snap):
        assert sp._slot_wait_message() is None


# AC5: tooltip text gives reason and retry state
def test_ac5_status_text(qdir):
    q = eq.status_text(eq.record_failure(1, "o/r", "timed out"))
    assert "timed out" in q and "retry queued" in q
    for _ in range(2):
        e = eq.record_failure(1, "o/r", "timed out")
    assert "no retry queued" in eq.status_text(e)


# AC6: skill lists failed / waiting estimates
def test_ac6_skill_doc_lists_failed_estimates():
    t = (ROOT / ".claude/skills/commander-bulk-create/SKILL.md").read_text()
    assert "estimate_failed" in t and "Estimates:" in t  # doc-only AC; no behaviour to run


# AC4/AC5 frontend behaviour: node --test
def test_frontend_node():
    r = subprocess.run(["node", "--test", str(ROOT / "tests/frontend/q4-estimates-3071.test.mjs")],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stdout + r.stderr
