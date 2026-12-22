"""AC tests for #3020 L1 flaky detector (behavioural, no HTTP)."""
import json
from types import SimpleNamespace as NS
from services.sprint_manager.repair import l1, flaky


def pol(on=True, cap=10):
    return NS(repairs=NS(L1=on), max_quarantines_per_queue=cap)


def go(tmp_path, ids, pass_plan, **kw):
    """pass_plan: id -> list of bools (pass per rerun)."""
    c = NS(runs=[], filed=[], committed=[], logs=[])
    idx = {}

    def runner(tids, ref):
        assert len(tids) == 1  # isolation
        t = tids[0]
        n = idx.get(t, 0); idx[t] = n + 1
        c.runs.append(t)
        ok = pass_plan[t][n]
        return ([] if ok else [t]), f"run-{t}-{n}", f"/logs/{t}-{n}.log"

    def filer(cluster, cids, proof):
        c.filed.append((cluster, list(cids), proof)); return 200 + len(c.filed)

    res = flaky.run_flaky_detector(
        ids, "abc", kw.get("policy", pol()), repo="o/r", commander_dir=tmp_path,
        runner=runner, issue_filer=filer, commit_file=c.committed.append,
        log=lambda **k: c.logs.append(k))
    return res, c


def test_two_of_three_passes_quarantined_flaky_with_logs_and_followup(tmp_path):
    res, c = go(tmp_path, ["m.py::a"], {"m.py::a": [True, False, True]})
    assert c.runs == ["m.py::a"] * 3
    assert res.handled and res.quarantined == ["m.py::a"] and res.not_flaky == []
    data = json.loads(l1.quarantine_path(tmp_path, "o/r").read_text())
    e = data["m.py::a"]
    assert e["reason"] == "flaky"
    assert e["proof"]["passes"] == 2 and len(e["proof"]["log"]) == 3
    assert e["follow_up_issue"] == 201 and len(c.filed) == 1
    assert c.committed and "quarantined as flaky" in c.logs[-1]["summary"]


def test_three_of_three_also_flaky(tmp_path):
    res, _ = go(tmp_path, ["m.py::a"], {"m.py::a": [True, True, True]})
    assert res.quarantined == ["m.py::a"]


def test_zero_or_one_pass_not_flaky_ladder_continues(tmp_path):
    res, c = go(tmp_path, ["m.py::a", "m.py::b"],
                {"m.py::a": [False, False, False], "m.py::b": [False, True, False]})
    assert res.quarantined == [] and res.not_flaky == ["m.py::a", "m.py::b"]
    assert not c.filed and not c.committed
    assert not l1.quarantine_path(tmp_path, "o/r").exists()


def test_mixed_only_flaky_quarantined(tmp_path):
    res, _ = go(tmp_path, ["m.py::a", "m.py::b"],
                {"m.py::a": [True, True, False], "m.py::b": [False, False, True]})
    assert res.quarantined == ["m.py::a"] and res.not_flaky == ["m.py::b"]


def test_policy_off_does_nothing(tmp_path):
    res, c = go(tmp_path, ["m.py::a"], {"m.py::a": [True] * 3}, policy=pol(on=False))
    assert not res.handled and c.runs == []
