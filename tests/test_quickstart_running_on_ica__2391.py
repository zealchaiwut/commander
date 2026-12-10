"""Issue #2391: docs/quickstart.md 'Running on ICA' section (behavioural doc checks)."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "quickstart.md"


def _section() -> str:
    text = DOC.read_text()
    m = re.search(r"^## Running on ICA\s*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    assert m, "missing '## Running on ICA' heading"
    return m.group(1)


def test_section_covers_all_points():
    s = _section()
    for needle in [
        "COMMANDER_CLAUDE_BIN", "claude-ica", "default", "not** a shell alias",
        "COMMANDER_AGENT_MODEL", "claude-sonnet-5-5", "EnvironmentVariables",
        "~/.config/claude-ica/env", "ICA_BASE_URL", "ICA_API_KEY",
        "ICA_BASE_MODEL", "chmod 600", "Never commit",
        'claude-ica -p "Reply with exactly: OK" --output-format json',
    ]:
        assert needle in s, needle


def _added_lines():
    base = "origin/sprint/sprint-1035"
    out = subprocess.run(["git", "diff", base + "...HEAD", "--", "docs/quickstart.md"],
                         cwd=ROOT, capture_output=True, text=True).stdout
    return [l[1:] for l in out.splitlines() if l.startswith("+") and not l.startswith("+++")]


def test_no_secrets_in_added_lines():
    added = "\n".join(_added_lines())
    assert not re.search(r"(sk-[A-Za-z0-9]{10,}|ICA_API_KEY\s*=\s*\S+|Bearer\s+\S{12,}|[A-Za-z0-9]{32,})", added)


def test_only_docs_and_tests_changed():
    out = subprocess.run(["git", "diff", "--name-only", "origin/sprint/sprint-1035...HEAD"],
                         cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert out, "no diff"
    for f in out:
        assert f == "docs/quickstart.md" or f.startswith("tests/test_") and "2391" in f, f
