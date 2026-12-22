"""AC tests for #3021 L1 auto-rebase (behavioural; local git only, no HTTP)."""
import subprocess
from types import SimpleNamespace as NS

import pytest

from services.sprint_manager.repair import rebase
from services.sprint_manager.repair.classify import MERGE_CONFLICT


def pol(on=True):
    return NS(repairs=NS(L1=on))


def sh(cwd, *a):
    subprocess.run(["git", "-C", str(cwd), *a], check=True, capture_output=True)


def setup(tmp_path, conflict):
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-b", "develop", str(origin)], check=True, capture_output=True)
    w = tmp_path / "w"
    subprocess.run(["git", "clone", str(origin), str(w)], check=True, capture_output=True)
    for k, v in (("user.email", "t@t"), ("user.name", "t")):
        sh(w, "config", k, v)
    (w / "a.txt").write_text("base\n")
    sh(w, "add", "."); sh(w, "commit", "-m", "base"); sh(w, "push", "origin", "develop")
    sh(w, "checkout", "-b", "sprint/sprint-9")
    (w / "a.txt" if conflict else w / "s.txt").write_text("sprint\n")
    sh(w, "add", "."); sh(w, "commit", "-m", "sprint"); sh(w, "push", "origin", "sprint/sprint-9")
    sh(w, "checkout", "develop")
    (w / "a.txt" if conflict else w / "d.txt").write_text("develop\n")
    sh(w, "add", "."); sh(w, "commit", "-m", "dev"); sh(w, "push", "origin", "develop")
    return w, origin


def run(w, **kw):
    logs, gates = [], []
    r = rebase.run_rebase("sprint/sprint-9", kw.get("policy", pol()), git=rebase.make_git(w),
                          rerun_gate=lambda: gates.append(1) or True,
                          log=lambda **k: logs.append(k))
    return r, logs, gates


def test_clean_rebase_pushes_force_with_lease_and_reruns_gate(tmp_path):
    w, origin = setup(tmp_path, conflict=False)
    r, logs, gates = run(w)
    assert r.rebased and r.pushed and r.gate_ok is True and gates == [1]
    assert logs[-1]["ok"] is True
    # remote sprint branch now contains develop's commit
    out = subprocess.run(["git", "-C", str(origin), "merge-base", "--is-ancestor", "develop", "sprint/sprint-9"])
    assert out.returncode == 0


def test_push_uses_force_with_lease():
    calls = []
    rebase.push_sprint_branch(lambda a: calls.append(a) or (0, ""), "sprint/sprint-9")
    assert calls == [["push", "--force-with-lease", "origin", "sprint/sprint-9:sprint/sprint-9"]]


def test_conflict_classified_merge_conflict_no_push_no_gate(tmp_path):
    w, origin = setup(tmp_path, conflict=True)
    before = subprocess.run(["git", "-C", str(origin), "rev-parse", "sprint/sprint-9"], capture_output=True, text=True).stdout
    r, logs, gates = run(w)
    assert r.classification == MERGE_CONFLICT and not r.pushed and gates == []
    after = subprocess.run(["git", "-C", str(origin), "rev-parse", "sprint/sprint-9"], capture_output=True, text=True).stdout
    assert before == after
    assert not (w / ".git" / "rebase-merge").exists()


@pytest.mark.parametrize("b", ["develop", "master", "main", "refs/heads/develop", "feature/1-x"])
def test_never_force_pushes_protected(b):
    calls = []
    with pytest.raises(rebase.ProtectedBranchError):
        rebase.push_sprint_branch(lambda a: calls.append(a) or (0, ""), b)
    with pytest.raises(rebase.ProtectedBranchError):
        rebase.run_rebase(b, pol(), git=lambda a: calls.append(a) or (0, ""), rerun_gate=lambda: True, log=lambda **k: None)
    assert calls == []


def test_policy_off_does_nothing():
    calls = []
    r = rebase.run_rebase("sprint/sprint-9", pol(False), git=lambda a: calls.append(a) or (0, ""),
                          rerun_gate=lambda: True, log=lambda **k: None)
    assert not r.handled and calls == []
