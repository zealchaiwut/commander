"""AC tests for #3017 failure classifier (behavioural, no HTTP)."""
import pytest
from services.sprint_manager.repair.classify import classify, Failure, CLASSES

FIXTURES = [
    ("heartbeat", Failure("coder", 1, "agent: no output or heartbeat for 600s"), "infra"),
    ("429", Failure("coder", 1, "API Error: 429 rate limit exceeded"), "infra"),
    ("worktree", Failure("coder", 128, "fatal: could not add worktree: failed to add worktree"), "infra"),
    ("no tests", Failure("tester", 5, "collected 0 items\n0 tests collected"), "gate_held"),
    ("held", Failure("finish", 1, "refused", {"held": True}), "gate_held"),
    ("pytest", Failure("tester", 1, "FAILED tests/test_x.py::t - AssertionError\n1 failed, 3 passed"), "ticket_code"),
    ("regression", Failure("finish", 1, "3 failed", {"new_failures": ["a"]}), "suite_regression"),
    ("preexisting", Failure("finish", 1, "3 failed", {"new_failures": [], "baseline_failures": ["a"]}), "preexisting_failures"),
    ("conflict", Failure("finish", 1, "CONFLICT (content): Merge conflict in a.py\nAutomatic merge failed"), "merge_conflict"),
    ("cred", Failure("finish", 128, "fatal: could not read Username for 'https://github.com': terminal prompts disabled"), "needs_human"),
    ("behind", Failure("finish", 1, "! [rejected] non-fast-forward; Updates were rejected"), "branch_behind"),
    ("flaky", Failure("tester", 1, "flaky test, passed on rerun"), "flaky_suspect"),
]

@pytest.mark.parametrize("name,f,exp", FIXTURES, ids=[x[0] for x in FIXTURES])
def test_fixture_classifies(name, f, exp):
    assert classify(f) == exp

def test_all_results_in_known_classes():
    for _, f, _ in FIXTURES:
        assert classify(f) in CLASSES
    assert set(CLASSES) == {"infra","gate_held","preexisting_failures","flaky_suspect","branch_behind","ticket_code","suite_regression","merge_conflict","needs_human"}

@pytest.mark.parametrize("f", [Failure(), Failure("coder", 3, "something bizarre"), Failure("x", None, "", {"weird": 1})])
def test_unknown_is_ticket_code(f):
    assert classify(f) == "ticket_code"
