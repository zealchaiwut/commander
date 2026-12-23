"""#3026 L2 ticket retry ladder — behavioural, injected fakes (no live calls)."""
from services.sprint_manager.autopilot_policy import Policy
from services.sprint_manager.repair.classify import Failure, TICKET_CODE
from services.sprint_manager.repair.l2_retry import run_ladder


class Harness:
    def __init__(self, tester_ok=False, whole_ok=False):
        self.calls, self.parked, self.logs = [], [], []
        self.t, self.w = tester_ok, whole_ok

    def run(self, policy, failure=None, **kw):
        failure = failure or Failure(step="tester", exit_code=1, log_tail="AssertionError")
        return run_ladder(
            7, failure, policy=policy,
            retry_tester=lambda n: (self.calls.append("tester_only"), self.t)[1],
            retry_whole=lambda n: (self.calls.append("whole_ticket"), self.w)[1],
            park=lambda n, r: self.parked.append((n, r)),
            log=lambda **k: self.logs.append(k),
            classification=kw.get("classification", TICKET_CODE),
        )


def test_ladder_order_then_park():
    h = Harness()
    r = h.run(Policy())
    assert h.calls == ["tester_only", "whole_ticket"]
    assert r.parked and not r.passed and h.parked and h.parked[0][0] == 7


def test_stops_when_tester_retry_passes():
    h = Harness(tester_ok=True)
    r = h.run(Policy())
    assert h.calls == ["tester_only"] and r.passed and not h.parked


def test_whole_ticket_pass():
    h = Harness(whole_ok=True)
    r = h.run(Policy())
    assert h.calls == ["tester_only", "whole_ticket"] and r.passed and not r.parked


def test_respects_max_attempts():
    h = Harness()
    r = h.run(Policy(max_attempts_per_ticket=2))
    assert h.calls == ["tester_only"] and r.parked and "max_attempts" in r.reason
    h2 = Harness()
    h2.run(Policy(max_attempts_per_ticket=1))
    assert h2.calls == [] and h2.parked


def test_needs_human_parks_immediately_with_reason():
    h = Harness()
    f = Failure(step="coder", exit_code=128, log_tail="fatal: Authentication failed for repo")
    r = run_ladder(7, f, policy=Policy(),
                   retry_tester=lambda n: h.calls.append("t"),
                   retry_whole=lambda n: h.calls.append("w"),
                   park=lambda n, rs: h.parked.append((n, rs)))
    assert h.calls == [] and r.parked
    assert "needs_human" in h.parked[0][1] and "Authentication failed" in h.parked[0][1]


def test_order_configurable_by_policy():
    h = Harness()
    h.run(Policy(retry_ladder=["whole_ticket", "tester_only"]))
    assert h.calls == ["whole_ticket", "tester_only"]
    h2 = Harness()
    h2.run(Policy(retry_ladder=["whole_ticket"]))
    assert h2.calls == ["whole_ticket"]


def test_skipped_when_L2_false():
    h = Harness()
    p = Policy()
    p.repairs.L2 = False
    r = h.run(p)
    assert not r.handled and h.calls == [] and h.parked == []
