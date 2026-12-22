"""#3024 revert the culprit ticket and continue — behavioural, fake git/runner (no live calls)."""
from services.sprint_manager.autopilot_policy import Policy
from services.sprint_manager.repair import revert as rv
from services.sprint_manager.repair.culprit import CulpritResult

IDS = ["tests/test_x.py::test_a", "tests/test_x.py::test_b"]


def culprit():
    return CulpritResult(culprit=2654, culprit_label="#2654", commit="abc1234567890", resolved=True)


def make_git(revert_rc=0):
    calls = []

    def git(args):
        calls.append(args)
        if args[:2] == ["rev-parse", "HEAD"]:
            n = sum(1 for a in calls if a[:1] == ["revert"] and a[:2] != ["revert", "--abort"])
            return 0, "revhead\n" if n else "orig\n"
        if args[0] == "revert" and args[1] != "--abort":
            return revert_rc, "" if revert_rc == 0 else "conflict"
        return 0, ""
    git.calls = calls
    return git


def go(runner, policy=None, git=None, **kw):
    git = git or make_git()
    recs, parks = [], []

    def record(*a, **k):
        recs.append((a, k))
        return len(recs)
    res = rv.revert_culprit(
        kw.pop("culprit", culprit()), IDS, policy=policy or Policy(), git=git, runner=runner,
        repo="o/r", repo_path="/tmp/x", sprint="sprint/sprint-1", autopilot_id="ap1",
        park=lambda t, r, b: parks.append((t, r, b)), record=record, **kw)
    return res, git, recs, parks


def test_ac1_green_after_revert_parks_with_ids_and_log_and_continues():
    res, git, recs, parks = go(lambda ids, c: ([], "run9", "/logs/gate.log"))
    assert ["revert", "-m", "1", "--no-edit", "abc1234567890"] in git.calls
    assert res.reverted and not res.sprint_failed and res.parked == [2654]
    t, repo, body = parks[0]
    assert t == 2654 and repo == "o/r"
    assert all(i in body for i in IDS) and "/logs/gate.log" in body
    assert not any(a[:2] == ["reset", "--hard"] for a in git.calls)


def test_ac1_still_red_rolls_back_and_does_not_park():
    res, git, recs, parks = go(lambda ids, c: (list(ids), "r", "l"))
    assert not res.reverted and res.parked == [] and parks == [] and recs == []
    assert ["reset", "--hard", "orig"] in git.calls


def test_ac1_revert_conflict_aborts_and_fails_sprint():
    res, git, recs, parks = go(lambda ids, c: ([], "r", "l"), git=make_git(revert_rc=1))
    assert ["revert", "--abort"] in git.calls and res.sprint_failed and parks == []


def test_ac2_cap_fails_sprint_without_reverting():
    p = Policy(max_reverts_per_sprint=2)
    res, git, recs, parks = go(lambda ids, c: ([], "r", "l"), policy=p, reverts_so_far=2)
    assert res.sprint_failed and not res.reverted and git.calls == [] and parks == []


def test_ac2_below_cap_allowed():
    p = Policy(max_reverts_per_sprint=2)
    res, *_ = go(lambda ids, c: ([], "r", "l"), policy=p, reverts_so_far=1)
    assert res.reverted and not res.sprint_failed


def test_ac2_unresolved_culprit_not_reverted():
    res, git, *_ = go(lambda ids, c: ([], "r", "l"),
                      culprit=CulpritResult(culprit=None, resolved=False))
    assert not res.reverted and git.calls == []


def test_ac3_logged_as_revert_and_park_undoable_and_in_ap_parked():
    res, git, recs, parks = go(lambda ids, c: ([], "run9", "/l.log"))
    kinds = [a[4] for a, k in recs]
    assert kinds == ["revert", "park"]
    assert all(k["ticket"] == 2654 for a, k in recs)
    assert recs[0][1]["commit_sha"] == "revhead"
    assert res.parked == [2654] and len(res.action_ids) == 2


def test_ac3_real_audit_rows_are_undoable(tmp_path, monkeypatch):
    from services.sprint_manager.repair import audit
    rows = []

    class Conn:
        def execute(self, sql, params=()):
            rows.append(params)
            class C: lastrowid = len(rows)
            return C()
        def commit(self): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False

    class DB:
        @staticmethod
        def get_conn(): return Conn()
        @staticmethod
        def _create_repair_actions_table(c): pass
    monkeypatch.setattr(audit, "_db", lambda: DB)
    p = []
    rv.revert_culprit(culprit(), IDS, policy=Policy(), git=make_git(), runner=lambda i, c: ([], "r", "l"),
                      repo="o/r", repo_path="/x", sprint="s", autopilot_id="ap", park=lambda *a: p.append(a))
    inserts = [r for r in rows if len(r) > 5]
    assert [r[5] for r in inserts] == ["revert", "park"]
    assert all(r[9] == 1 for r in inserts)  # undoable
