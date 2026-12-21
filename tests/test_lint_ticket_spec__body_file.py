"""lint_ticket_spec.py --body-file: lint a body before gh issue create/edit."""
import importlib.util
import io
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("lint_ticket_spec", ROOT / "scripts" / "lint_ticket_spec.py")
lint = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lint)

GOOD = """## What & Why

Depends on: #12

Users need X because Y.

## Acceptance Criteria

- [ ] The page shows X:
  - sub-detail stays a plain bullet
- [x] Unit tests for X.

## Design Refs

- DESIGN.md#sprint-board

## UAT Test Steps

1. Open the board and click X.
   **Expected:** X appears.

## Out of Scope

- Y.
"""


def run(argv, stdin=None, monkeypatch=None):
    if stdin is not None:
        monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    with pytest.raises(SystemExit) as e:
        lint.main(argv)
    return e.value.code


def failing(body):
    return [label for label, ok, _ in lint.check_body(body) if not ok]


def test_good_body_passes(tmp_path):
    p = tmp_path / "b.md"
    p.write_text(GOOD)
    assert run(["--body-file", str(p)]) == 0
    assert failing(GOOD) == []


def test_blank_template_fails_every_section():
    body = (ROOT / ".github" / "ISSUE_TEMPLATE" / "feature.md").read_text()
    assert failing(body) == [label for _, label in lint._SECTIONS]


def test_plain_acceptance_bullet_fails():
    body = GOOD.replace("- [x] Unit tests for X.", "- Unit tests for X.")
    assert failing(body) == ["Acceptance Criteria"]


def test_empty_checkbox_placeholder_fails():
    body = GOOD.replace("- [ ] The page shows X:\n  - sub-detail stays a plain bullet\n- [x] Unit tests for X.", "- [ ] ")
    assert failing(body) == ["Acceptance Criteria"]


@pytest.mark.parametrize("heading", ["## What & Why", "## Design Refs", "## UAT Test Steps", "## Out of Scope"])
def test_missing_section_fails(heading):
    assert failing(GOOD.replace(heading, "## Notes")) != []


def test_unnumbered_uat_steps_fail():
    body = GOOD.replace("1. Open the board and click X.", "Open the board and click X.")
    assert failing(body) == ["UAT Test Steps / Test Plan"]


def test_stdin_body(monkeypatch):
    assert run(["--body-file", "-"], stdin=GOOD, monkeypatch=monkeypatch) == 0
    assert run(["--body-file", "-"], stdin="no sections", monkeypatch=monkeypatch) == 1


def test_issue_and_body_file_are_exclusive(tmp_path):
    assert run(["--issue", "1", "--body-file", "x"]) == 2
