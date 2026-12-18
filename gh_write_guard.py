"""Shared GitHub-write guard for every pytest root (issue #2961).

One module, loaded by the root ``conftest.py``, ``tests/conftest.py`` and
``apps/dashboard/tests/conftest.py``, so a run rooted at any of them fails a test
that tries a real GitHub write:

  * ``_gh_no_prod_write_guard`` (session): httpx post/patch/delete, httpx.Client.send
    and ``gh api -X <write>`` subprocesses aimed at the production repo (#2074/#2141).
  * ``_forbid_live_gh_issue_mutations`` (per test): ``gh issue create|edit|comment|
    close|reopen|delete`` (#2883). Opt out with ``@pytest.mark.allow_gh_mutation``.
"""
from __future__ import annotations

import os

import pytest

from operator_env import OPERATOR_ENV_VARS, scrub_os_environ  # noqa: F401

# Scrub at import (conftest load) so it precedes any app import (issue #2962).
scrub_os_environ()


@pytest.fixture(scope="session", autouse=True)
def _scrub_operator_env():
    """Keep operator auth/runtime env out of the suite (issue #2962).

    Tests that need a var set it with ``monkeypatch``.
    """
    scrub_os_environ()
    yield

# ── GitHub production-write guard (AC3, issue #2074) ─────────────────────────

_PROD_REPO = "zealchaiwut/commander"
# Include trailing slash so "commander-issue-test" is never matched.
_PROD_REPO_URL_FRAGMENT = f"api.github.com/repos/{_PROD_REPO}/"


def _make_gh_write_guard(original_fn, method_name: str):
    """Return a wrapper that aborts if a GitHub write targets the production repo.

    Mirrors the git_no_mutation fixture pattern: any test that makes an httpx
    POST/PATCH/DELETE to api.github.com/repos/zealchaiwut/commander receives an
    AssertionError immediately with enough context to locate the offending call.

    Test-level mock.patch() calls to httpx override this wrapper for their duration
    (as expected — mocked tests don't reach real GitHub at all).
    """
    def _guarded(*args, **kwargs):
        url = str(args[0]) if args else str(kwargs.get("url", ""))
        if _PROD_REPO_URL_FRAGMENT in url:
            raise AssertionError(
                f"\nSAFETY ABORT: test attempted GitHub {method_name} to the production repo!\n"
                f"  URL:  {url}\n"
                f"  Repo: {_PROD_REPO}\n"
                "Tests must never write to zealchaiwut/commander.  Use "
                "GITHUB_ISSUE_TEST_REPO for any GitHub write operations in tests "
                "(see issue #2074)."
            )
        return original_fn(*args, **kwargs)
    return _guarded


def _make_client_send_guard(original_fn):
    """Return a wrapper for httpx.Client.send that blocks writes to the production repo.

    Covers code paths that construct an httpx.Client instance and call client.post(),
    client.patch(), etc. — these bypass the module-level httpx.post/patch/delete guards
    wrapped by _make_gh_write_guard (issue #2141).
    """
    _WRITE_METHODS = frozenset({"POST", "PATCH", "DELETE", "PUT"})

    def _guarded(self, request, **kwargs):
        if request.method in _WRITE_METHODS:
            url = str(request.url)
            if _PROD_REPO_URL_FRAGMENT in url:
                raise AssertionError(
                    f"\nSAFETY ABORT: test attempted GitHub {request.method} to the "
                    f"production repo via httpx.Client!\n"
                    f"  URL:  {url}\n"
                    f"  Repo: {_PROD_REPO}\n"
                    "Tests must never write to zealchaiwut/commander.  Use "
                    "GITHUB_ISSUE_TEST_REPO for any GitHub write operations in tests "
                    "(see issue #2074/#2141)."
                )
        return original_fn(self, request, **kwargs)
    return _guarded


_GH_SUBPROCESS_WRITE_METHODS = frozenset({"POST", "PATCH", "DELETE", "PUT"})


def _is_gh_api_prod_write(args) -> bool:
    """Return True if args is a gh api call with a write method targeting the prod repo.

    Detects both -X POST and --method POST flag forms. Only matches gh api subcommand
    calls — gh issue/pr/label etc. are not checked (issue #2141).
    """
    if not isinstance(args, (list, tuple)) or len(args) < 3:
        return False
    if args[0] != "gh" or args[1] != "api":
        return False
    args_list = list(args)
    method = None
    for i, arg in enumerate(args_list):
        if arg in ("-X", "--method") and i + 1 < len(args_list):
            method = args_list[i + 1].upper()
            break
    if method not in _GH_SUBPROCESS_WRITE_METHODS:
        return False
    # Match both /repos/owner/repo/ (absolute) and repos/owner/repo/ (relative),
    # including full URLs. Trailing slash prevents matching commander-test as commander.
    _prod_path = f"repos/{_PROD_REPO}/"
    for arg in args_list[2:]:
        if not arg.startswith("-") and _prod_path in arg:
            return True
    return False


def _make_gh_subprocess_guard(original_fn):
    """Return a wrapper for subprocess.run/Popen that blocks gh api prod writes.

    Any call matching _is_gh_api_prod_write raises AssertionError before spawning
    a process, so no GitHub API quota is consumed and no production mutation occurs
    (issue #2141).
    """
    def _guarded(args, **kwargs):
        if _is_gh_api_prod_write(args):
            raise AssertionError(
                f"\nSAFETY ABORT: test attempted gh api write to the production repo!\n"
                f"  Command: {list(args)!r}\n"
                f"  Repo: {_PROD_REPO}\n"
                "Tests must never write to zealchaiwut/commander via gh api subprocess.  "
                "Use GITHUB_ISSUE_TEST_REPO for any GitHub write operations in tests "
                "(see issue #2074/#2141)."
            )
        return original_fn(args, **kwargs)
    return _guarded


@pytest.fixture(scope="session", autouse=True)
def _gh_no_prod_write_guard():
    """Block httpx and subprocess write calls to the production GitHub repo for the session.

    Wraps at session startup:
      - httpx.post / httpx.patch / httpx.delete  (module-level functions)
      - httpx.Client.send                         (covers client instance writes)
      - subprocess.run / subprocess.Popen         (covers gh api write subprocesses)

    Any call whose URL/command targets api.github.com/repos/zealchaiwut/commander raises
    AssertionError immediately with enough context to locate the offending call.

    Individual test mocks (patch.object(github_milestones.httpx, "post", …)) are
    applied *on top of* this wrapper and override it for the test's lifetime —
    properly mocked tests are not affected.
    """
    import httpx as _httpx
    import subprocess as _subprocess
    import unittest.mock as _mock

    _p1 = _mock.patch.object(_httpx, "post",   _make_gh_write_guard(_httpx.post,   "POST"))
    _p2 = _mock.patch.object(_httpx, "patch",  _make_gh_write_guard(_httpx.patch,  "PATCH"))
    _p3 = _mock.patch.object(_httpx, "delete", _make_gh_write_guard(_httpx.delete, "DELETE"))
    _p4 = _mock.patch.object(_httpx.Client, "send", _make_client_send_guard(_httpx.Client.send))
    _p5 = _mock.patch.object(_subprocess, "run",   _make_gh_subprocess_guard(_subprocess.run))
    _p6 = _mock.patch.object(_subprocess, "Popen", _make_gh_subprocess_guard(_subprocess.Popen))
    _p1.start()
    _p2.start()
    _p3.start()
    _p4.start()
    _p5.start()
    _p6.start()
    try:
        yield
    finally:
        _p6.stop()
        _p5.stop()
        _p4.stop()
        _p3.stop()
        _p2.stop()
        _p1.stop()



# ── Mutating-gh guard (issue #2883) ────────────────────────────────────────────
#
# Tests that reached POST /api/tickets/create (or any `gh issue create|edit|
# comment|close` call) without a mock created real tickets in the live repo.
# This autouse fixture wraps ``subprocess.run`` / ``subprocess.Popen`` for the
# duration of each test: a real ``gh issue <mutating-verb>`` invocation raises
# instead of reaching GitHub. Tests that replace ``subprocess.run`` with a mock
# (the double) never hit the wrapper. Opt in with ``@pytest.mark.allow_gh_mutation``.
_GH_MUTATING_ISSUE_VERBS = frozenset({"create", "edit", "comment", "close", "reopen", "delete"})


def _gh_mutation_in(cmd):
    """Return 'gh issue <verb>' if cmd is a mutating gh issue call, else None."""
    if isinstance(cmd, (str, bytes)) or cmd is None:
        return None
    try:
        parts = [os.fsdecode(c) for c in cmd]
    except TypeError:
        return None
    if len(parts) >= 3 and os.path.basename(parts[0]) == "gh":
        if parts[1] == "issue" and parts[2] in _GH_MUTATING_ISSUE_VERBS:
            return f"gh issue {parts[2]}"
    return None


@pytest.fixture(autouse=True)
def _forbid_live_gh_issue_mutations(request, monkeypatch):
    if request.node.get_closest_marker("allow_gh_mutation"):
        yield
        return
    import subprocess

    test_id = request.node.nodeid
    real_run = subprocess.run
    real_popen = subprocess.Popen

    def _refuse(what):
        raise RuntimeError(
            f"Test {test_id} attempted a live `{what}` against GitHub. Mock the gh layer "
            "(github_client.create_issue / subprocess.run) or mark the test "
            "@pytest.mark.allow_gh_mutation (issue #2883)."
        )

    def guarded_run(*args, **kwargs):
        cmd = args[0] if args else kwargs.get("args")
        what = _gh_mutation_in(cmd)
        if what:
            _refuse(what)
        return real_run(*args, **kwargs)

    def guarded_popen(*args, **kwargs):
        cmd = args[0] if args else kwargs.get("args")
        what = _gh_mutation_in(cmd)
        if what:
            _refuse(what)
        return real_popen(*args, **kwargs)

    monkeypatch.setattr(subprocess, "run", guarded_run)
    monkeypatch.setattr(subprocess, "Popen", guarded_popen)
    yield
