#!/usr/bin/env python3
"""Lint a GitHub issue body against the ticket template (issue #1485).

The template (``.github/ISSUE_TEMPLATE/feature.md``) has five required
sections: ``## What & Why``, ``## Acceptance Criteria`` (top-level items are
``- [ ]`` checkboxes), ``## Design Refs``, ``## UAT Test Steps`` and
``## Out of Scope``. Prints a per-section present/missing summary to stdout.

Usage:
    python3 scripts/lint_ticket_spec.py --issue 1485 [--repo owner/repo]
    python3 scripts/lint_ticket_spec.py --body-file body.md     # before gh issue create/edit
    python3 scripts/lint_ticket_spec.py --body-file - < body.md

Exit codes:
    0  every section present and well-formed
    1  one or more sections missing or malformed (or the body/issue could not be read)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

from services.sprint_manager.ticket_spec import parse_ticket_spec  # noqa: E402

_ENV_FILE = _REPO_ROOT / "apps" / "dashboard" / ".env"

_SECTIONS = [
    ("what_why", "What & Why"),
    ("acceptance_criteria", "Acceptance Criteria"),
    ("design_refs", "Design References"),
    ("test_plan", "UAT Test Steps / Test Plan"),
    ("out_of_scope", "Out of Scope"),
]

_HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$", re.MULTILINE)
_WHAT_WHY_RE = re.compile(r"what\s*(?:&|and)\s*why", re.IGNORECASE)
_TOP_BULLET_RE = re.compile(r"^[-*]\s+(.*)$")
_CHECKBOX_RE = re.compile(r"^[-*]\s+\[[ xX]\]\s+\S")
_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_STEP_RE = re.compile(r"^[ \t]*\d+\.[ \t]+\S", re.MULTILINE)


def _section_text(body: str, pattern: re.Pattern) -> str:
    """Raw text under the first heading matching *pattern*, up to the next heading."""
    matches = list(_HEADING_RE.finditer(body))
    for i, m in enumerate(matches):
        if pattern.fullmatch(m.group(1).strip()):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
            return body[m.end():end].strip()
    return ""


def _ac_problem(body: str) -> str | None:
    """At least one item; every top-level item a ``- [ ] text`` checkbox."""
    text = _section_text(body, re.compile(r"acceptance(?:\s+criteria)?", re.IGNORECASE))
    items = [ln for ln in text.splitlines() if _TOP_BULLET_RE.match(ln)]
    bad = [ln for ln in items if not _CHECKBOX_RE.match(ln)]
    if bad:
        return f"{len(bad)} item(s) not a '- [ ] text' checkbox, first: {bad[0][:60]}"
    if not items:
        return "no '- [ ]' items"
    return None


def check_body(body: str) -> list[tuple[str, bool, str]]:
    """Return ``(label, ok, note)`` per template section. Pure; never raises."""
    body = _COMMENT_RE.sub("", body or "")  # template hints are not content
    spec = parse_ticket_spec(body)
    spec["what_why"] = _section_text(body, _WHAT_WHY_RE)
    results = []
    for key, label in _SECTIONS:
        ok, note = bool(spec[key]), ""
        if key == "acceptance_criteria":
            problem = _ac_problem(body)
            ok, note = problem is None, problem or ""
        elif key == "test_plan" and ok and not _STEP_RE.search(spec[key]):
            ok, note = False, "no numbered step with text"
        results.append((label, ok, note))
    return results


def _load_env() -> None:
    if not _ENV_FILE.exists():
        return
    for line in _ENV_FILE.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())


def _fetch_issue(issue_num: int, repo: str) -> dict:
    try:
        result = subprocess.run(
            ["gh", "api", f"repos/{repo}/issues/{issue_num}"],
            capture_output=True,
            text=True,
            check=True,
        )
    except subprocess.CalledProcessError as e:
        print(
            f"error: gh API call failed for issue #{issue_num} in {repo}",
            file=sys.stderr,
        )
        if e.stderr:
            print(e.stderr.rstrip(), file=sys.stderr)
        sys.exit(1)
    raw = json.loads(result.stdout)
    return {
        "number": raw.get("number"),
        "title": raw.get("title", ""),
        "body": raw.get("body") or "",
    }


def _detect_repo() -> str:
    try:
        result = subprocess.run(
            [
                "gh", "repo", "view",
                "--json", "nameWithOwner",
                "-q", ".nameWithOwner",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError:
        return "zealchaiwut/commander"


def report(title: str, body: str) -> bool:
    """Print the per-section summary for *body*. Returns True if it passes."""
    print(title)
    print()
    results = check_body(body)
    for label, ok, note in results:
        status = "✅ present" if ok else "❌ missing"
        print(f"  {status}  {label}" + (f" ({note})" if note else ""))
    print()
    bad = [label for label, ok, _ in results if not ok]
    if bad:
        print(f"Missing sections: {', '.join(bad)}")
    else:
        print("All sections present.")
    return not bad


def lint(issue_num: int, repo: str) -> bool:
    """Lint issue N. Returns True if all sections present."""
    issue = _fetch_issue(issue_num, repo)
    return report(f"Issue #{issue_num}: {issue['title']}", issue["body"])


def _read_body_file(path: str) -> str:
    try:
        return sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    except OSError as e:
        print(f"error: cannot read body file {path}: {e}", file=sys.stderr)
        sys.exit(1)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(
        description="Lint an issue body against the ticket template.",
    )
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--issue", type=int, help="Issue number to lint")
    src.add_argument("--body-file", metavar="PATH",
                     help="Lint a body file before posting it ('-' reads stdin)")
    parser.add_argument(
        "--repo", default=None, help="owner/repo (default: auto-detect)"
    )
    args = parser.parse_args(argv)

    if args.body_file:
        ok = report(f"Body: {args.body_file}", _read_body_file(args.body_file))
    else:
        _load_env()
        ok = lint(args.issue, args.repo or _detect_repo())
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
