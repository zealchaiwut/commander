"""#3025 L3 fixer agent — behavioural, fake git/agent/gate (no live calls)."""
from pathlib import Path

from services.sprint_manager.autopilot_policy import Policy
from services.sprint_manager.repair import fixer as fx

ROOT = Path(__file__).resolve().parent.parent


class FakeGit:
    """Simulates a repo: agent() mutates state; git() answers queries."""
    def __init__(self, files=None, commits=1, lines=(5, 3)):
        self.files = files if files is not None else ["services/a.py"]
        self.commits, self.lines = commits, lines
        self.calls = []
        self.agent_prompts = []
        self.moved = False

    def agent(self, prompt):
        self.agent_prompts.append(prompt)
        self.moved = self.commits > 0

    def __call__(self, args):
        self.calls.append(args)
        if args[:2] == ["rev-parse", "HEAD"]:
            return 0, "newsha\n" if self.moved else "basesha\n"
        if args[0] == "diff" and "--numstat" in args:
            a, d = self.lines
            return 0, "".join(f"{a}\t{d}\t{f}\n" for f in self.files)
        if args[0] == "diff":
            return 0, "diff text"
        if args[0] == "rev-list":
            return 0, f"{self.commits}\n"
        return 0, ""


def go(git=None, policy=None, gate=lambda: True, agent="default", **kw):
    git = git or FakeGit()
    recs, logs = [], []

    def record(*a, **k):
        recs.append((a, k))
        return 7
    res = fx.run_fixer(
        kw.pop("failure_class", "merge_conflict"), kw.pop("ids", ["a.py"]),
        policy=policy or Policy(), git=git, gate=gate, ticket_body="body",
        ticket=5, repo="o/r", sprint="sprint/s", autopilot_id="ap",
        agent=git.agent if agent == "default" else agent,
        record=record, log=lambda **k: logs.append(k), **kw)
    return res, git, recs, logs


def test_ac1_fixer_agent_definition_and_prompt_inputs():
    text = (ROOT / ".claude/agents/fixer.md").read_text()
    assert text.startswith("---") and "name: fixer" in text
    res, git, _, _ = go(failure_class="merge_conflict", ids=["x.py"])
    p = git.agent_prompts[0]
    assert p.startswith("/fixer") and "CONFLICT_FILES" in p and "- x.py" in p
    assert "TICKET_BODY:\nbody" in p and "DIFF:\ndiff text" in p
    assert "MAX_CHANGED_LINES: 200" in p and ".github" in p
    res, git, _, _ = go(failure_class="ticket_test_failure", ids=["t::a"])
    assert "FAILING_IDS" in git.agent_prompts[0]


def test_ac2_accepted_fix_gate_green_logged():
    res, git, recs, logs = go()
    assert res.fixed and not res.park and res.commit == "newsha" and res.changed_lines == 8
    assert recs and recs[0][0][3:5] == ("L3", "fixer")
    assert not any(c[:2] == ["reset", "--hard"] for c in git.calls)
    assert logs[0]["ok"] is True


def test_ac2_over_max_lines_rejected_and_reset():
    res, git, recs, _ = go(git=FakeGit(lines=(150, 60)))
    assert not res.fixed and res.park and "max_changed_lines" in res.reason
    assert ["reset", "--hard", "basesha"] in git.calls and recs == []


def test_ac2_forbidden_github_path_rejected_and_parked():
    res, git, recs, _ = go(git=FakeGit(files=[".github/workflows/ci.yml"]))
    assert not res.fixed and res.park and "forbidden" in res.reason
    assert ["reset", "--hard", "basesha"] in git.calls and recs == []


def test_ac2_other_tests_forbidden_but_allowed_test_ok():
    res, git, _, _ = go(git=FakeGit(files=["tests/test_other.py"]))
    assert res.park and not res.fixed
    res, git, _, _ = go(git=FakeGit(files=["tests/test_mine.py"]), allowed_tests=["tests/test_mine.py"])
    assert res.fixed


def test_ac2_gate_red_after_fix_resets_and_parks():
    res, git, recs, _ = go(gate=lambda: False)
    assert res.park and not res.fixed and ["reset", "--hard", "basesha"] in git.calls and recs == []


def test_ac3_one_attempt_only_and_failure_parks():
    n = []

    def boom(p):
        n.append(p)
        raise RuntimeError("x")
    res, git, _, _ = go(agent=boom)
    assert len(n) == 1 and res.park and not res.fixed and "agent failed" in res.reason
    res, git, _, _ = go(git=FakeGit(commits=0))
    assert res.park and "no commit" in res.reason
    res, git, _, _ = go(git=FakeGit(commits=2))
    assert res.park and ["reset", "--hard", "basesha"] in git.calls


def test_ac4_skipped_when_L3_fixer_false():
    pol = Policy()
    pol.repairs.L3_fixer = False
    git = FakeGit()
    res, _, recs, _ = go(git=git, policy=pol)
    assert res.skipped and not res.park and git.agent_prompts == [] and recs == []


def test_ac4_default_agent_uses_cheap_model_and_llm_slot(monkeypatch):
    import subprocess
    from services.sprint_manager import llm_slots
    seen = {}
    entered = []

    class G:
        def __enter__(s): entered.append(1)
        def __exit__(s, *a): entered.append(2)
    monkeypatch.setattr(llm_slots, "gate", lambda role: G())
    monkeypatch.setattr(subprocess, "run", lambda cmd, **k: seen.update(cmd=cmd, env=k["env"]) or None)
    fx.default_agent("/fixer x", repo_path="/tmp")
    assert "--model" in seen["cmd"] and "haiku" in seen["cmd"][seen["cmd"].index("--model") + 1]
    assert entered == [1, 2] and seen["env"]["CLAUDE_AGENT_ROLE"] == "fixer"
