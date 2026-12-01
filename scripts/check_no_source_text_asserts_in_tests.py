#!/usr/bin/env python3
"""Block NEW source-text assertions in tests (CLAUDE.md rule, issue #1746).

Acceptance tests must execute the feature and assert behavior. A test that reads
a source/markup file and asserts a literal appears in it (``assert "x" in src``)
or regex-searches it (``re.search(p, html)``) breaks on every refactor and proves
nothing about runtime behavior.

~190 legacy test files already do this. They are grandfathered in
``tests/.source-text-allowlist`` (a baseline, to be shrunk, never grown). This
check fails when a test file NOT in the allowlist and NOT a sanctioned #2181
exception contains such an assertion.

A file is flagged when it both reads a file's text (``read_text(`` /
``.read()`` / ``readFileSync``) AND has an assertion whose subject is a
source-like variable (``src``, ``source``, ``html``, ``content``, ``text``,
``js``, ``css``, ``code``, ``*_src``, ``*_html``, ``*_source``, ``*_text``).

Exit codes: 0 clean, 1 violations found.

Usage:
    python3 scripts/check_no_source_text_asserts_in_tests.py [TESTS_DIR]
    python3 scripts/check_no_source_text_asserts_in_tests.py --list   # print flagged files
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# Sanctioned exceptions (CLAUDE.md, issue #2181) — never flagged.
SANCTIONED = {
    "test_2158__fbox_mobile_rule_deduplicated.py",
    "css-dedup-fbox-2158.test.mjs",
}

_SUBJECT = r"(?:src|source|html|content|text|js|css|code|\w+_(?:src|html|source|text|content))"

# assert "literal" in src   /   assert "lit" not in src
_ASSERT_IN = re.compile(
    r"""^\s*assert\s+(?:not\s+)?[rbf]?(['"]).+?\1\s+(?:not\s+)?in\s+""" + _SUBJECT + r"""\b""",
)
# assert re.search(pat, src)   /   assert re.search(pat, html) is not None
_ASSERT_RE = re.compile(r"^\s*assert\s+(?:not\s+)?re\.(?:search|match|findall)\(.+,\s*" + _SUBJECT + r"\b")
# assertIn("lit", src)
_ASSERT_IN_UT = re.compile(r"self\.assert(?:Not)?In\(\s*[rbf]?(['\"]).+?\1\s*,\s*" + _SUBJECT + r"\b")

_READS_FILE = re.compile(r"read_text\(|\.read\(\)|readFileSync|open\(")


def violations_in(text: str) -> list[int]:
    """Return 1-based line numbers of source-text assertions, or [] if the file
    does not read any file text."""
    if not _READS_FILE.search(text):
        return []
    hits = []
    for n, line in enumerate(text.splitlines(), 1):
        if _ASSERT_IN.search(line) or _ASSERT_RE.search(line) or _ASSERT_IN_UT.search(line):
            hits.append(n)
    return hits


def load_allowlist(tests_root: Path) -> set[str]:
    p = tests_root / ".source-text-allowlist"
    if not p.exists():
        return set()
    return {
        Path(line.strip()).name
        for line in p.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }


def flagged_files(tests_root: Path) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    for path in sorted(tests_root.rglob("test_*.py")):
        if "frontend" in path.parts:
            continue
        hits = violations_in(path.read_text(encoding="utf-8", errors="replace"))
        if hits:
            out[path.name] = hits
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("path", nargs="?", default=None)
    ap.add_argument("--list", action="store_true", help="print every flagged file (baseline generation)")
    args = ap.parse_args(argv)

    root = Path(args.path) if args.path else Path(__file__).resolve().parent.parent / "tests"
    flagged = flagged_files(root)
    if args.list:
        for name in flagged:
            print(name)
        return 0

    allowed = load_allowlist(root) | SANCTIONED
    bad = {n: h for n, h in flagged.items() if n not in allowed}
    if not bad:
        print("check_no_source_text_asserts_in_tests: OK — no new source-text assertions")
        return 0
    print("check_no_source_text_asserts_in_tests: FAIL — source-text assertions in non-grandfathered tests:\n")
    for name, lines in bad.items():
        print(f"  {name}: lines {', '.join(map(str, lines[:8]))}")
    print(
        "\nAssert behavior instead (TestClient / call the function with mocked boundaries; "
        "Node --test with a fetch spy). See CLAUDE.md 'AC tests must exercise behavior, not "
        "source text' (#1746). Do not add files to tests/.source-text-allowlist."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
