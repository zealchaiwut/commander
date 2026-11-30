"""Tests for #2391 — Running on ICA section in docs/quickstart.md (docs-only ticket)."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "origin/develop"


def _section() -> str:
    text = (ROOT / "docs" / "quickstart.md").read_text()
    m = re.search(r"^## Running on ICA\s*$(.*?)(?=^## |\Z)", text, re.S | re.M)
    assert m, "no '## Running on ICA' H2 section"
    return m.group(1)


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout


def _merge_base():
    return _git("merge-base", BASE, "HEAD").strip()


def test_ac1_section_covers_all_points():
    s = _section()
    assert re.search(r"COMMANDER_CLAUDE_BIN", s) and "claude-ica" in s
    assert "launchd" in s and "PATH" in s and "alias" in s
    assert "COMMANDER_AGENT_MODEL" in s and "claude-sonnet-5-5" in s
    assert "EnvironmentVariables" in s
    assert "~/.config/claude-ica/env" in s
    for v in ("ICA_BASE_URL", "ICA_API_KEY", "ICA_BASE_MODEL"):
        assert v in s
    assert "chmod 600" in s
    assert 'claude-ica -p "Reply with exactly: OK" --output-format json' in s


def test_ac2_no_secrets_in_diff():
    mb = _merge_base()
    added = [l[1:] for l in _git("diff", mb, "HEAD").splitlines()
             if l.startswith("+") and not l.startswith("+++")]
    assert added
    for line in added:
        assert not re.search(r"(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._-]{20,})", line)
        m = re.search(r"ICA_API_KEY\s*[=:]\s*(\S+)", line)
        assert not m, f"key value present: {line}"


def test_ac3_only_docs_and_own_tests_change():
    mb = _merge_base()
    files = set(_git("diff", "--name-only", mb, "HEAD").split())
    allowed = {"docs/quickstart.md", "tests/test_docs_running_on_ica__2391.py"}
    assert files <= allowed, files - allowed
    assert "docs/quickstart.md" in files


def test_ac4_stale_docs_check_inputs_sane():
    # CI check can't run locally; verify the doc remains well-formed:
    # fences balanced and the section is not duplicated.
    text = (ROOT / "docs" / "quickstart.md").read_text()
    assert text.count("```") % 2 == 0
    assert len(re.findall(r"^## Running on ICA\s*$", text, re.M)) == 1
