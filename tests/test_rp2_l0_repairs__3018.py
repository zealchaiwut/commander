"""AC tests for #3018 L0 repairs (behavioural, no HTTP)."""
import subprocess
from types import SimpleNamespace as NS
from services.sprint_manager.repair.classify import Failure
from services.sprint_manager.repair import l0


def policy(on=True):
    return NS(repairs=NS(L0=on))


def harness(retry=(False,), gate=(False,)):
    calls = NS(sleeps=[], logs=[], retry=0, gate=0, cleanup=0, order=[])
    r, g = list(retry), list(gate)

    def retry_step():
        calls.retry += 1
        return r.pop(0) if r else False

    def rerun_gate():
        calls.gate += 1
        calls.order.append("gate")
        return g.pop(0) if g else False

    def cleanup():
        calls.cleanup += 1
        calls.order.append("cleanup")
        return True
    return calls, dict(retry_step=retry_step, rerun_gate=rerun_gate, cleanup=cleanup,
                       log=lambda **kw: calls.logs.append(kw), sleep=calls.sleeps.append)


INFRA = Failure("coder", 1, "agent: no output or heartbeat for 600s")
RATE = Failure("coder", 1, "API Error: 429 rate limit exceeded")
HELD = Failure("finish", 1, "refused", {"held": True})


def test_infra_waits_2min_and_retries_max_2():
    c, kw = harness()
    res = l0.run_l0(INFRA, policy(), **kw)
    assert c.sleeps == [120, 120] and c.retry == 2
    assert res.escalate and not res.recovered


def test_infra_recovers_on_retry():
    c, kw = harness(retry=(False, True))
    res = l0.run_l0(INFRA, policy(), **kw)
    assert res.recovered and not res.escalate and res.attempts == 2 and c.retry == 2


def test_429_waits_15min():
    c, kw = harness(retry=(True,))
    l0.run_l0(RATE, policy(), **kw)
    assert c.sleeps == [900]


def test_gate_held_cleans_then_reruns_gate_only_max_2():
    c, kw = harness()
    res = l0.run_l0(HELD, policy(), **kw)
    assert c.order == ["cleanup", "gate", "cleanup", "gate"]
    assert c.retry == 0 and res.escalate and not res.recovered


def test_gate_held_recovers():
    c, kw = harness(gate=(True,))
    res = l0.run_l0(HELD, policy(), **kw)
    assert res.recovered and c.gate == 1


def test_attempts_logged_as_non_undoable_repairs():
    c, kw = harness()
    l0.run_l0(INFRA, policy(), **kw)
    assert [(x["kind"], x["reversible"]) for x in c.logs] == [("infra", False)] * 2
    c, kw = harness()
    l0.run_l0(HELD, policy(), **kw)
    assert [(x["kind"], x["reversible"]) for x in c.logs] == [("gate", False)] * 2


def test_skipped_when_policy_L0_false():
    for f in (INFRA, HELD):
        c, kw = harness()
        res = l0.run_l0(f, policy(False), **kw)
        assert not res.handled and c.sleeps == [] and c.logs == [] and c.retry == c.gate == c.cleanup == 0


def test_worktree_add_failure_goes_to_gate_recovery_not_coder():
    f = Failure("coder", 128, "fatal: could not add worktree: failed to add worktree")
    c, kw = harness(gate=(True,))
    res = l0.run_l0(f, policy(), **kw)
    assert res.recovered and c.cleanup == 1 and c.gate == 1 and c.retry == 0
    assert c.logs[0]["kind"] == "gate"


def test_cleanup_gate_worktrees_removes_stale_gate_worktree(tmp_path):
    repo = tmp_path / "repo"
    sh = lambda *a: subprocess.run(a, check=True, capture_output=True)
    sh("git", "init", "-q", str(repo))
    sh("git", "-C", str(repo), "-c", "user.email=a@b", "-c", "user.name=a", "commit", "--allow-empty", "-qm", "i")
    gate = tmp_path / "gate-wt"
    sh("git", "-C", str(repo), "worktree", "add", "-q", str(gate), "-b", "g")
    assert l0.cleanup_gate_worktrees(repo)
    assert not gate.exists()
