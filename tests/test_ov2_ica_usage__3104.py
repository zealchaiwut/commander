"""Issue #3104 - OV2: provider recorded per token_usage row; ICA slots chip."""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).parent.parent
for _p in (str(REPO_ROOT), str(REPO_ROOT / "apps" / "dashboard")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

NA_JS = REPO_ROOT / "apps/dashboard/static/src/overview/needs-attention.js"


@pytest.fixture()
def client():
    import db
    import server as srv
    from fastapi.testclient import TestClient

    db.init_db()
    with db.get_conn() as c:
        c.execute("DELETE FROM token_usage")
        c.commit()
    yield TestClient(srv.app)
    with db.get_conn() as c:
        c.execute("DELETE FROM token_usage")
        c.commit()


def _post_usage(client):
    return client.post("/api/token-usage", json={
        "session_id": "s3104", "working_dir": "/x/proj", "input_tokens": 10,
        "output_tokens": 5, "agent_role": "coder", "model_name": "m"})


def _rows():
    import db
    with db.get_conn() as c:
        return [dict(r) for r in c.execute("SELECT provider FROM token_usage")]


@pytest.mark.parametrize("eff,expected", [("ica", "ica"), ("subscription", "subscription")])
def test_ac1_row_records_effective_provider(client, eff, expected):
    from routers.logs_service import TokenUsageEvent, receive_token_usage
    ev = TokenUsageEvent(session_id="s3104", working_dir="/x/proj", input_tokens=10,
                         output_tokens=5, agent_role="coder", model_name="m")
    with patch("services.sprint_manager.llm_slots.effective_provider", return_value=eff):
        assert receive_token_usage(ev)
    assert _rows()[-1]["provider"] == expected


def _seed(provider=None, profile=None, inp=100):
    import db
    ts = (datetime.now(timezone.utc) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with db.get_conn() as c:
        c.execute(
            "INSERT INTO token_usage (session_id, project, input_tokens, output_tokens,"
            " recorded_at, agent_role, model_name, ccproxy_profile, provider)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            ("s", "o/r", inp, 0, ts, "coder", "m", profile, provider))
        c.commit()


def test_ac2_summary_reads_recorded_provider(client):
    _seed(provider="ica", inp=700)
    _seed(provider="subscription", inp=30)
    j = client.get("/api/usage/summary?window=today").json()
    assert j["providers"]["ica"]["total"] == 700
    assert j["providers"]["subscription"]["total"] == 30


def test_ac2_cmdr_usage_formats_providers(client):
    _seed(provider="ica", inp=700)
    j = client.get("/api/usage/summary?window=today").json()
    import importlib.util
    spec = importlib.util.spec_from_file_location("cmdr", REPO_ROOT / "scripts/cmdr.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    out = m.fmt_usage(j)
    assert "ica: total=700" in out


def test_ac3_old_rows_unknown_unless_ccproxy_profile(client):
    _seed(provider=None, profile=None, inp=11)
    _seed(provider=None, profile="p", inp=22)
    j = client.get("/api/usage/summary?window=today").json()
    assert j["providers"]["unknown"]["total"] == 11
    assert j["providers"]["ica"]["total"] == 22
    assert j["providers"]["subscription"]["total"] == 0


def _node(expr, arg):
    code = (f"import('{NA_JS}').then(m=>{{const d={json.dumps(arg)};"
            f"process.stdout.write(String({expr}))}})")
    return subprocess.run(["node", "-e", code], capture_output=True, text=True,
                          check=True, timeout=60).stdout


SNAP = {"provider": "ica", "cap": 3, "waiting": 2, "in_use": [
    {"role": "coder", "issue": 5, "project": "o/r"},
    {"role": "tester", "issue": 6, "project": "o/r"},
    {"role": "coder", "issue": 7, "project": "o/q"}]}


def test_ac4_single_chip_with_tooltip():
    h = _node("m.slotsChipHtml(d)", SNAP)
    assert h.count("<span") == 1
    assert "ICA 3 of 3 slots busy" in h
    assert 'data-ref="ov.ica-slots"' in h
    assert "o/r · #5 · coder" in h and "o/q · #7 · coder" in h
    assert "2 waiting" in h


def test_ac4_old_chips_removed():
    assert _node("typeof m.usageChipsHtml", {}) == "undefined"


def test_ac4_loadusage_renders_chip_from_slots_only():
    code = f"""
import('{NA_JS}').then(async m=>{{
  const host={{innerHTML:''}}; const urls=[];
  const root={{querySelector:()=>host}};
  await m.loadUsage(root, async u=>{{urls.push(u); return {json.dumps(SNAP)}}});
  process.stdout.write(JSON.stringify({{urls, html:host.innerHTML}}))}})"""
    out = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True,
                                    check=True, timeout=60).stdout)
    assert out["urls"] == ["/api/llm/slots"]
    assert "ICA 3 of 3 slots busy" in out["html"]


@pytest.mark.parametrize("snap", [
    {"provider": "subscription", "cap": 3, "waiting": 0, "in_use": []}, None])
def test_ac5_hidden_when_not_ica(snap):
    assert _node("m.slotsChipHtml(d)", snap) == ""


def test_ac5_loadusage_hidden_on_subscription():
    code = f"""
import('{NA_JS}').then(async m=>{{
  const host={{innerHTML:'x'}}; const root={{querySelector:()=>host}};
  await m.loadUsage(root, async()=>({json.dumps({"provider":"subscription","cap":3,"waiting":0,"in_use":[]})}));
  process.stdout.write(host.innerHTML)}})"""
    assert subprocess.run(["node", "-e", code], capture_output=True, text=True,
                          check=True, timeout=60).stdout == ""


def test_slots_snapshot_includes_project(tmp_path, monkeypatch):
    from services.sprint_manager import llm_slots
    monkeypatch.setattr(llm_slots, "slots_dir", lambda: tmp_path)
    monkeypatch.setattr(llm_slots, "effective_provider", lambda: "ica")
    with llm_slots.acquire("ica", "coder", 9, 5, project="o/r"):
        snap = llm_slots.snapshot()
    assert snap["in_use"] and snap["in_use"][0]["project"] == "o/r"
