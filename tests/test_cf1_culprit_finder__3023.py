"""#3023 culprit finder — behavioural tests with fake git + fake runner (no live calls)."""
from services.sprint_manager.repair import culprit as c
from services.sprint_manager.repair.classify import GATE_HELD, SUITE_REGRESSION

IDS = ["tests/test_x.py::test_a"]


def make_git(subjects):
    calls = []
    shas = [f"sha{i}" for i in range(len(subjects))]

    def git(args):
        calls.append(args)
        if args[0] == "log":
            return 0, "".join(f"{s}\t{t}\n" for s, t in zip(shas, subjects))
        return 0, ""
    git.calls, git.shas = calls, shas
    return git


def subjects(n):
    return [f"Merge feature/{100+i}-x into sprint/sprint-1 (issue #{100+i})" for i in range(n)]


def runner_failing_from(git, first_bad_idx, seen=None):
    bad = set(git.shas[first_bad_idx:]) if first_bad_idx is not None else set()

    def run(ids, commit, wt):
        if seen is not None:
            seen.append((tuple(ids), commit))
        return set(ids) if commit in bad else set()
    return run


def test_ac1_finds_first_failing_merge_ticket_b():
    git = make_git(subjects(5))
    seen = []
    r = c.find_culprit(IDS, "sprint/sprint-1", git=git, runner=runner_failing_from(git, 2, seen))
    assert r.culprit == 102 and r.culprit_label == "#102" and r.commit == "sha2"
    assert r.resolved
    assert all(ids == tuple(IDS) for ids, _ in seen)  # only newly failing ids run
    assert r.runs < 5 + 2  # bisect, not linear


def test_ac1_first_merge_is_culprit():
    git = make_git(subjects(3))
    r = c.find_culprit(IDS, "s", git=git, runner=runner_failing_from(git, 0))
    assert r.culprit == 100


def test_ac1_none_when_not_reproducible_reclassifies():
    git = make_git(subjects(3))
    r = c.find_culprit(IDS, "s", git=git, runner=runner_failing_from(git, None))
    assert r.culprit is None and r.culprit_label == "none"
    assert r.classification == GATE_HELD


def test_ac1_none_when_failing_at_base():
    git = make_git(subjects(3))
    r = c.find_culprit(IDS, "s", git=git, runner=lambda ids, commit, wt: set(ids))
    assert r.culprit_label == "none" and r.classification == GATE_HELD


def test_ac2_timeout_unresolved_and_worktree_removed():
    git = make_git(subjects(4))
    t = iter(range(0, 10**6, 1000))  # clock jumps 1000s each call
    r = c.find_culprit(IDS, "s", git=git, runner=runner_failing_from(git, 1),
                       clock=lambda: next(t))
    assert r.resolved is False and "timeout" in r.reason
    assert r.culprit is None and r.classification == SUITE_REGRESSION
    assert c.TIME_LIMIT_S == 20 * 60
    assert any(a[:2] == ["worktree", "add"] for a in git.calls)
    assert any(a[:2] == ["worktree", "remove"] for a in git.calls)


def test_ac2_throwaway_worktree_removed_on_success_and_logged():
    git = make_git(subjects(2))
    logs = []
    c.find_culprit(IDS, "s", git=git, runner=runner_failing_from(git, 1), log=lambda **k: logs.append(k))
    assert any(a[:2] == ["worktree", "remove"] for a in git.calls)
    assert logs and logs[0]["culprit"] == "#101"
