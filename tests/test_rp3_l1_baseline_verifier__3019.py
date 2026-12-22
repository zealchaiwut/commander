"""AC tests for #3019 L1 baseline verifier + quarantine (behavioural, no HTTP)."""
import json
from types import SimpleNamespace as NS
import pytest
from services.sprint_manager.repair import l1
from services.sprint_manager.repair.classify import SUITE_REGRESSION, TICKET_CODE


def pol(on=True, cap=10):
    return NS(repairs=NS(L1=on), max_quarantines_per_queue=cap)


def run(tmp_path, ids, base_failing, on=True, cap=10, so_far=0):
    calls = NS(runner=[], filed=[], committed=[], logs=[])

    def runner(tids, commit):
        calls.runner.append((list(tids), commit))
        return set(base_failing) & set(tids), "run-1", "/logs/run-1.log"

    def filer(cluster, cids, proof):
        calls.filed.append((cluster, list(cids)))
        return 100 + len(calls.filed)

    res = l1.run_l1(ids, "abc123", pol(on, cap), repo="o/r", commander_dir=tmp_path,
                    runner=runner, issue_filer=filer,
                    commit_file=calls.committed.append,
                    log=lambda **kw: calls.logs.append(kw), quarantined_so_far=so_far)
    return res, calls


def test_verify_preexisting_runs_on_base_commit_and_returns_failing():
    seen = []
    def runner(ids, commit):
        seen.append((ids, commit))
        return {"a::t1"}, "r", "l"
    out, run_id, log = l1.verify_preexisting(["a::t1", "a::t2"], "base", runner=runner)
    assert seen == [(["a::t1", "a::t2"], "base")]
    assert out == ["a::t1"] and run_id == "r" and log == "l"


def test_only_ids_failing_on_both_quarantined_with_proof_and_committed(tmp_path):
    res, c = run(tmp_path, ["m1.py::a", "m1.py::b"], {"m1.py::a"})
    assert res.quarantined == ["m1.py::a"]
    p = l1.quarantine_path(tmp_path, "o/r")
    data = json.loads(p.read_text())
    assert list(data) == ["m1.py::a"]
    e = data["m1.py::a"]
    assert e["reason"] == "preexisting"
    assert e["proof"] == {"commit": "abc123", "run_id": "run-1", "log": "/logs/run-1.log"}
    assert e["follow_up_issue"] == 101
    assert c.committed == [p]


def test_one_followup_per_module_cluster_with_template_body(tmp_path):
    res, c = run(tmp_path, ["m1.py::a", "m1.py::b", "m2.py::c"],
                 {"m1.py::a", "m1.py::b", "m2.py::c"})
    assert sorted(f[0] for f in c.filed) == ["m1.py", "m2.py"]
    assert len(c.filed) == 2
    body = l1.followup_issue_body("m1.py", ["m1.py::a"], {"commit": "x", "run_id": "r"})
    for h in ("## What & Why", "## Acceptance Criteria", "## UAT Test Steps"):
        assert h in body


def test_branch_only_failure_never_quarantined_and_classified(tmp_path):
    res, c = run(tmp_path, ["m1.py::a"], set())
    assert res.quarantined == [] and res.regressions == ["m1.py::a"]
    assert res.classification == TICKET_CODE
    assert not l1.quarantine_path(tmp_path, "o/r").exists()
    assert c.committed == [] and c.filed == []
    res2, _ = run(tmp_path, ["m1.py::a", "m1.py::b"], set())
    assert res2.classification == SUITE_REGRESSION


def test_respects_max_quarantines_per_queue(tmp_path):
    res, _ = run(tmp_path, ["m::a", "m::b", "m::c"], {"m::a", "m::b", "m::c"}, cap=2, so_far=1)
    assert res.quarantined == ["m::a"] and res.capped == ["m::b", "m::c"]


def test_skipped_when_L1_false(tmp_path):
    res, c = run(tmp_path, ["m::a"], {"m::a"}, on=False)
    assert not res.handled and c.runner == []
    assert not l1.quarantine_path(tmp_path, "o/r").exists()


def test_missing_harness_raises_clear_error(tmp_path):
    with pytest.raises(l1.HarnessMissing):
        l1.default_runner(["m::a"], "abc", repo_root=tmp_path)
