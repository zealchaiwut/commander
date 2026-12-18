"""Issue #2952 — recorder writes where the gate reads; /api/baseline/status.

In-process only: pytest run is mocked, GitHub never touched.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from services.sprint_manager.commander_paths import discover_commander_dir  # noqa: E402
from services.sprint_manager.merge_baseline import baseline_path  # noqa: E402

_spec = importlib.util.spec_from_file_location("rtb2952", ROOT / "scripts" / "record_test_baseline.py")
rtb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rtb)

REPO = "acme/widget"


@pytest.fixture
def layout(tmp_path):
    proj = tmp_path / "proj"
    clone = proj / "tester"
    (proj / ".commander").mkdir(parents=True)
    (proj / ".commander" / "sprint.yaml").write_text("x: 1\n")
    (clone / ".commander").mkdir(parents=True)
    return proj, clone


def _args(**kw):
    base = dict(repo=REPO, ref="develop", pytest_args="tests/ -q", timeout=10,
                python=None, commander_dir=None, force_path=False, dry_run=False)
    base.update(kw)
    return argparse.Namespace(**base)


def _fake_run(*a, **k):
    return SimpleNamespace(stdout="FAILED tests/t.py::a\n1 failed, 4 passed in 1s\n", stderr="")


@pytest.fixture
def mocked(monkeypatch):
    import services.sprint_manager.pytest_runner as pr
    monkeypatch.setattr(pr, "run_pytest", _fake_run)
    monkeypatch.setattr(rtb, "_head_sha", lambda r: "abc")
    monkeypatch.setattr(rtb, "_git_describe_ref", lambda r: "develop")


# AC1
def test_ac1_output_path_equals_gate_read_path(layout, mocked, capsys):
    proj, clone = layout
    rtb._record(_args(), clone, gate_root=clone)
    gate = baseline_path(REPO, discover_commander_dir(clone))
    assert gate.parent.parent == (proj / ".commander")
    assert gate.exists()
    assert not baseline_path(REPO, clone / ".commander").exists()


def test_ac1_explicit_commander_dir_overrides_with_force(layout, mocked):
    proj, clone = layout
    rtb._record(_args(commander_dir=str(clone / ".commander"), force_path=True), clone, gate_root=clone)
    assert baseline_path(REPO, clone / ".commander").exists()
    assert not baseline_path(REPO, proj / ".commander").exists()


# AC2
def test_ac2_prints_absolute_path(layout, mocked, capsys):
    proj, clone = layout
    rtb._record(_args(), clone, gate_root=clone)
    out = capsys.readouterr().out
    assert str(baseline_path(REPO, proj / ".commander").resolve()) in out


def test_ac2_refuses_mismatch_without_force(layout, mocked, capsys):
    proj, clone = layout
    with pytest.raises(SystemExit) as e:
        rtb._record(_args(commander_dir=str(clone / ".commander")), clone, gate_root=clone)
    assert e.value.code not in (0, None)
    assert "gate reads" in capsys.readouterr().err
    assert not baseline_path(REPO, clone / ".commander").exists()


# AC3
def test_ac3_default_timeout_2400(monkeypatch):
    monkeypatch.delenv("COMMANDER_BASELINE_TIMEOUT", raising=False)
    captured = {}

    def fake_record(args, *a, **k):
        captured["t"] = args.timeout

    monkeypatch.setattr(rtb, "_record", fake_record)
    monkeypatch.setattr(rtb, "dirty_paths", lambda r: [])
    monkeypatch.setattr(sys, "argv", ["x", "--repo", REPO])
    rtb.main()
    assert captured["t"] == 2400


def test_ac3_timeout_from_env(monkeypatch):
    monkeypatch.setenv("COMMANDER_BASELINE_TIMEOUT", "3000")
    captured = {}
    monkeypatch.setattr(rtb, "_record", lambda args, *a, **k: captured.update(t=args.timeout))
    monkeypatch.setattr(rtb, "dirty_paths", lambda r: [])
    monkeypatch.setattr(sys, "argv", ["x", "--repo", REPO])
    rtb.main()
    assert captured["t"] == 3000


# AC4
@pytest.fixture
def client(layout, monkeypatch):
    proj, clone = layout
    from routers import baseline_status as bs
    import routers.docs_service as ds
    monkeypatch.setattr(ds, "resolve_clone_root", lambda p: clone)
    app = FastAPI()
    app.include_router(bs.router)
    return TestClient(app), proj


def test_ac4_status_returns_path_date_counts(client):
    c, proj = client
    p = baseline_path(REPO, proj / ".commander")
    from services.sprint_manager.merge_baseline import Baseline, save_baseline
    save_baseline(Baseline(project=REPO, failed=7, passed=90, skipped=2, errored=3,
                           recorded_at="2026-12-13T10:00:00+00:00"), proj / ".commander")
    r = c.get("/api/baseline/status", params={"project": REPO})
    assert r.status_code == 200
    d = r.json()
    assert d["path"] == str(p)
    assert d["recorded_at"].startswith("2026-12-13")
    assert (d["failed"], d["passed"], d["errored"]) == (7, 90, 3)
    assert "2026-12-13" in d["summary"]


def test_ac4_status_no_baseline(client):
    c, _ = client
    d = c.get("/api/baseline/status", params={"project": REPO}).json()
    assert d["exists"] is False and d["failed"] is None


def test_ac4_status_is_read_only(client):
    c, _ = client
    assert c.post("/api/baseline/status", params={"project": REPO}).status_code == 405


def test_ac4_registered_in_real_app():
    import server as srv
    r = TestClient(srv.app, raise_server_exceptions=False,
                   client=("127.0.0.1", 5000)).get("/api/baseline/status")
    assert r.status_code == 422  # route exists; required ?project= missing
