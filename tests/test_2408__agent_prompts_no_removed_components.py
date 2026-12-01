"""Issue #2408: agent prompts must not reference deleted gates or the orchestrator."""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

PROMPT_DIRS = [
    REPO_ROOT / ".claude" / "agents",
    REPO_ROOT / "apps" / "dashboard" / ".claude" / "agents",
]

# Removed components; a prompt that names one tells the agent to expect a check
# that no longer runs. CLAUDE.md "There are no quality gates" is the reference.
DENYLIST = [
    r"COMMANDER_GATE_MONOLITH",
    r"\borchestrator\b",
    r"\bsub-?agents?\b",
    r"parallel mode",
    r"gates\.py",
    r"pipeline\.py",
    r"coder-no-test-edits",
    r"merge-preview gate",
    r"design gate",
    r"design-contract gate",
    r"contract gate",
    r"quality gates \(",
    r"_revert_to_sit",
    r"sprint_manager\.py",
]


def _prompts() -> list[Path]:
    files = []
    for d in PROMPT_DIRS:
        files.extend(sorted(d.glob("*.md")))
    return files


def test_prompt_dirs_have_files():
    assert any(p.parent == PROMPT_DIRS[0] for p in _prompts())
    assert any(p.parent == PROMPT_DIRS[1] for p in _prompts())


def test_no_removed_component_names_in_prompts():
    hits = []
    for path in _prompts():
        text = path.read_text(encoding="utf-8")
        for pat in DENYLIST:
            for m in re.finditer(pat, text, flags=re.IGNORECASE):
                line = text.count("\n", 0, m.start()) + 1
                hits.append(f"{path.relative_to(REPO_ROOT)}:{line}: {m.group(0)}")
    assert not hits, "Removed components referenced in agent prompts:\n" + "\n".join(hits)


def test_coder_and_tester_state_what_is_enforced():
    for name in ("coder.md", "tester.md"):
        text = (REPO_ROOT / ".claude" / "agents" / name).read_text(encoding="utf-8")
        assert "baseline-delta" in text, name
        assert "CI" in text, name
