#!/usr/bin/env python3
"""Fail when a test file calls the ticket create route without a mock (issue #2883).

A test that POSTs /api/tickets/create (or calls create_issue / create_ticket)
creates a real GitHub issue unless GitHub is faked. A file passes when it uses
an in-process double (TestClient together with patch/monkeypatch/mock), or is
listed in scripts/unmocked_ticket_create_allowlist.txt. The allowlist is
shrink-only: a `# max-entries: N` ceiling is enforced and stale entries fail.

Usage: python3 scripts/check_no_unmocked_ticket_create_in_tests.py [TESTS_DIR ...]
Exit: 0 clean, 1 violations.
"""
from __future__ import annotations

import io
import re
import sys
import tokenize
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ALLOWLIST = REPO / "scripts" / "unmocked_ticket_create_allowlist.txt"

_CREATES = re.compile(r"/api/tickets/create|\bgh\b.{0,40}[\"']issue[\"'],\s*[\"']create[\"']")
_CALLS = re.compile(r"\b(client|c|r|session|http)\.(post|request)\(|subprocess\.(run|Popen)|\bcreate_issue\(")
# Junk-looking titles (issue #2961): `Test ...`, `AC<n> test:...`, `[TESTER-...`, `auto-test`.
# A test file that carries such a title anywhere is treated as creating that issue
# and needs a gh double, even when it does not name the create route literally.
_JUNK_TITLE_CASE = re.compile(
    r"""(?:["']title["']\s*:|\btitle\s*=|--title["',\s]+)\s*f?["'](?:Test |AC\d+ test:|\[TESTER-)"""
    r"""|(?:["']title["']\s*:|\btitle\s*=|--title["',\s]+)\s*f?["'][^"'\n]*auto-test"""
)
_LIVE_CLIENT = re.compile(r"httpx\.(Async)?Client\s*\(|requests\.(post|request)\s*\(")
_DOUBLE = re.compile(
    r"TestClient\s*\(|monkeypatch\.setattr|\bpatch(\.object|\.dict)?\s*\(|MagicMock|AsyncMock"
    r"|allow_gh_mutation"
)


def _allowlist() -> tuple[set[str], int | None]:
    if not ALLOWLIST.exists():
        return set(), None
    text = ALLOWLIST.read_text(encoding="utf-8")
    m = re.search(r"^#\s*max-entries:\s*(\d+)\s*$", text, re.M)
    names = {
        Path(l.strip()).name
        for l in text.splitlines()
        if l.strip() and not l.strip().startswith("#")
    }
    return names, int(m.group(1)) if m else None


def _code_only(text: str) -> str:
    """Source with string literals blanked, so fixture text is not read as a live client."""
    try:
        toks = tokenize.generate_tokens(io.StringIO(text).readline)
        return "".join(t.string for t in toks if t.type not in (tokenize.STRING, tokenize.COMMENT))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return text


def junk_title_unmocked(path: Path) -> bool:
    """True if the file builds a create-ticket call with a junk title and no double."""
    text = path.read_text(encoding="utf-8", errors="replace")
    if not _JUNK_TITLE_CASE.search(text):
        return False
    if not (_CREATES.search(text) or re.search(r"\bcreate_(issue|ticket)\(", text)):
        return False
    if not _CALLS.search(text) and not _LIVE_CLIENT.search(_code_only(text)):
        return False
    return bool(_LIVE_CLIENT.search(_code_only(text))) or not _DOUBLE.search(text)


def violates(path: Path) -> bool:
    text = path.read_text(encoding="utf-8", errors="replace")
    if junk_title_unmocked(path):
        return True
    if not _CREATES.search(text):
        return False
    # Merely naming the route (e.g. a route-table listing) is not a call.
    if not _CALLS.search(text):
        return False
    # A live client against a running server can never be guarded in-process,
    # so a stray patch() elsewhere in the file does not excuse it.
    if _LIVE_CLIENT.search(_code_only(text)):
        return True
    return not _DOUBLE.search(text)


def main(argv: list[str]) -> int:
    roots = [Path(a) for a in argv] or [REPO / "tests", REPO / "apps" / "dashboard" / "tests"]
    allowed, ceiling = _allowlist()
    problems: list[str] = []
    if ceiling is not None and len(allowed) > ceiling:
        problems.append(f"allowlist has {len(allowed)} entries, above ceiling {ceiling}; it may only shrink")
    seen: set[str] = set()
    for root in roots:
        for f in sorted(root.rglob("*.py")) if root.is_dir() else [root]:
            if f.name == "conftest.py":
                continue
            seen.add(f.name)
            if f.name in allowed:
                continue
            if violates(f):
                problems.append(f"{f}: creates a ticket (or uses a junk title: Test /AC<n> test:/[TESTER-/auto-test) without a GitHub double")
    if not argv:
        problems += [f"stale allowlist entry: {n}" for n in sorted(allowed - seen)]
    if problems:
        print("check_no_unmocked_ticket_create_in_tests: FAIL", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        print("  Fix: use TestClient(srv.app) and patch github_client.create_issue "
              "(and the estimator background task).", file=sys.stderr)
        return 1
    print("check_no_unmocked_ticket_create_in_tests: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
