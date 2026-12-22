"""Issue #3015 — cmdr autopilot CLI, skill, docs. urlopen is faked; no live HTTP."""
import io
import json
import sys
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cmdr  # noqa: E402

ENV = {"COMMANDER_URL": "http://x.invalid", "COMMANDER_API_TOKEN": "tok", "COMMANDER_PROJECT": "o/default"}

PREVIEW = {"queues": [{"project": "o/r", "sprints": [
    {"label": "sprint-1", "readiness": "ready"},
    {"label": "sprint-2", "readiness": "fix_first", "reason": "2 tickets"},
    {"label": "sprint-3", "readiness": "running_joins_first"}]}], "est_end": "2026-12-23T04:10:00"}
STATUS = {"autopilot_id": "ap_1", "status": "running", "stop_at": "2026-12-23T06:00:00",
          "queues": [{"project": "o/r", "state": "running", "position": {"x": 1, "y": 3}}],
          "current_step": {"project": "o/r", "sprint": "sprint-1", "step": "coding"},
          "repairs_count": 2, "parked": [1]}


class Resp(io.BytesIO):
    status = 200
    def __enter__(self): return self
    def __exit__(self, *a): return False


@pytest.fixture
def net(monkeypatch):
    calls, routes = [], {}
    def fake(req, timeout=None):
        body = json.loads(req.data) if req.data else None
        path = req.full_url.split("x.invalid")[1]
        calls.append((req.get_method(), path, body))
        r = routes[(req.get_method(), path)]
        return Resp(json.dumps(r).encode())
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    return calls, routes


@pytest.fixture(autouse=True)
def _cap(capsys):
    global _CAP
    _CAP = capsys


def run(argv):
    _CAP.readouterr()
    rc = cmdr.main(argv, env=ENV)
    return rc, _CAP.readouterr().out


def test_ac1_start_prints_id_queues_est_end(net):
    calls, routes = net
    routes[("POST", "/api/autopilot")] = {"autopilot_id": "ap_1", **PREVIEW}
    rc, out = run(["autopilot", "start", "--project", "o/r", "--sprints", "sprint-1,sprint-2",
                   "--until", "06:00", "--no-fixer"])
    assert rc == 0
    assert "ap_1" in out and "o/r" in out and "sprint-1" in out and "est_end: 04:10" in out
    m, p, body = calls[0]
    assert body["projects"] == [{"project": "o/r", "sprints": ["sprint-1", "sprint-2"]}]
    assert body["policy"] == {"stop_at": "06:00", "repairs": {"L3_fixer": False}}


def test_ac1_all_ready_default_and_multi_project(net):
    calls, routes = net
    routes[("POST", "/api/autopilot")] = {"autopilot_id": "ap_1", **PREVIEW}
    assert run(["autopilot", "start", "--project", "a/b", "--project", "c/d", "--all-ready"])[0] == 0
    assert calls[0][2]["projects"] == [{"project": "a/b", "sprints": "all_ready"},
                                       {"project": "c/d", "sprints": "all_ready"}]


def test_ac1_sprints_and_all_ready_conflict(net):
    rc, _ = run(["autopilot", "start", "--project", "o/r", "--sprints", "a", "--all-ready"])
    assert rc == cmdr.EXIT_BAD_INPUT
    assert not net[0]


def test_ac2_preview_readiness_wording_no_side_effect(net):
    calls, routes = net
    routes[("POST", "/api/autopilot/preview")] = PREVIEW
    rc, out = run(["autopilot", "preview", "--project", "o/r"])
    assert rc == 0
    assert "1. sprint-1 — ready" in out
    assert "2. sprint-2 — fix first (2 tickets)" in out
    assert "3. sprint-3 — running · joins as first" in out
    assert [c[1] for c in calls] == ["/api/autopilot/preview"]


def test_ac2_status_fixed_format(net):
    calls, routes = net
    routes[("GET", "/api/autopilot/latest")] = STATUS
    rc, out = run(["autopilot", "status"])
    assert rc == 0
    assert out.strip().splitlines() == [
        "autopilot ap_1: running · stop at 06:00",
        "  o/r: running · sprint 1/3",
        "step: o/r sprint-1 coding",
        "repairs: 2 · parked: 1"]


@pytest.mark.parametrize("act", ["stop", "pause", "resume"])
def test_ac2_control_actions_use_active_run(net, act):
    calls, routes = net
    routes[("GET", "/api/autopilot/active")] = {"autopilot_id": "ap_1"}
    routes[("POST", f"/api/autopilot/ap_1/{act}")] = {"ok": True}
    rc, out = run(["autopilot", act])
    assert rc == 0 and "ap_1" in out
    assert calls[-1][:2] == ("POST", f"/api/autopilot/ap_1/{act}")


def test_ac2_stop_without_active_run_is_not_found(net):
    net[1][("GET", "/api/autopilot/active")] = None
    assert run(["autopilot", "stop"])[0] == cmdr.EXIT_NOT_FOUND


def test_ac2_report(net):
    calls, routes = net
    routes[("GET", "/api/autopilot/ap_9/report")] = {"markdown": "# Report\nok\n"}
    rc, out = run(["autopilot", "report", "ap_9"])
    assert rc == 0 and out.strip() == "# Report\nok"


def test_ac2_status_watch_repeats(net, monkeypatch):
    calls, routes = net
    routes[("GET", "/api/autopilot/latest")] = STATUS
    sleeps = []
    def fake_sleep(s):
        sleeps.append(s)
        if len(sleeps) == 2:
            raise KeyboardInterrupt
    monkeypatch.setattr(cmdr.time, "sleep", fake_sleep)
    rc, out = run(["autopilot", "status", "--watch", "2"])
    assert rc == 0 and sleeps == [120, 120]
    assert out.count("autopilot ap_1: running") == 2


def test_ac2_start_requires_token(net):
    rc = cmdr.main(["autopilot", "start", "--project", "o/r"], env={"COMMANDER_URL": "http://x.invalid"})
    assert rc == cmdr.EXIT_BAD_INPUT and not net[0]


def test_ac3_skill_flow():
    t = (ROOT / ".claude/skills/commander-autopilot/SKILL.md").read_text()
    body = t.split("---", 2)[2]
    # ordered preview -> start -> status, and no orchestration leftovers
    i, j, k = (body.index(s) for s in ("cmdr autopilot preview", "cmdr autopilot start", "cmdr autopilot status"))
    assert i < j < k
    for forbidden in ("overnight start", "sleep 300", "retry-child", "preflight"):
        assert forbidden not in body
    for phrase in ("overnight sprint", "autopilot", "run these overnight"):
        assert phrase in t.split("---", 2)[1]
    assert len(body.splitlines()) < 40


def test_ac4_docs_updated():
    cm = (ROOT / "docs/cmdr.md").read_text()
    ag = (ROOT / "docs/agent-guide.md").read_text()
    for sub in ("start", "preview", "status", "stop", "pause", "resume", "report"):
        assert sub in cm.split("cmdr autopilot")[1]
    assert "--until" in cm and "--no-fixer" in cm and "--all-ready" in cm
    assert "cmdr autopilot" in ag
