"""Issue #2708 — docs and skills point to the cmdr CLI. No HTTP calls."""
import argparse
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = (ROOT / "docs/cmdr.md").read_text()
SKILLS = {n: (ROOT / f".claude/skills/commander-{n}/SKILL.md").read_text()
          for n in ("autopilot", "status", "usage", "bulk-create")}


def _parser():
    spec = importlib.util.spec_from_file_location("cmdr_mod", ROOT / "scripts/cmdr.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.build_parser()


def _subparsers():
    p = _parser()
    act = next(a for a in p._actions if isinstance(a, argparse._SubParsersAction))
    return act.choices


def _section(name):
    m = re.search(rf"^### `cmdr {re.escape(name)}\b.*?(?=^#{{2,3}} |\Z)", DOC, re.S | re.M)
    return m.group(0) if m else ""


def test_every_command_documented_with_flags_example_exit_codes():
    for name, sp in _subparsers().items():
        sec = _section(name)
        assert sec, f"{name} undocumented"
        assert "$ cmdr" in sec, f"{name} lacks example"
        assert "Exit codes" in sec or name == "overnight" or "exit" in sec.lower(), name
        for act in sp._actions:
            for opt in act.option_strings:
                if opt in ("-h", "--help", "--json", "--verbose"):
                    continue
                assert opt in sec, f"{name} flag {opt} undocumented"


def test_documented_commands_exist():
    real = set(_subparsers())
    documented = set(re.findall(r"^### `cmdr ([a-z-]+)", DOC, re.M))
    assert documented == real


def test_documented_flags_exist_in_real_parser():
    subs = _subparsers()
    for name in subs:
        header = re.search(rf"^### `cmdr {re.escape(name)}\b([^\n]*)`", DOC, re.M).group(1)
        real = {o for a in subs[name]._actions for o in a.option_strings}
        for flag in re.findall(r"--[a-z-]+", header):
            assert flag in real, f"{name}: doc flag {flag} not real"


def test_recipes_cover_required_workflows_using_only_cmdr():
    rec = DOC.split("## Recipes", 1)[1]
    for kw in ("overnight", "retry", "sign", "bulk"):
        assert kw in rec.lower()
    for line in rec.splitlines():
        s = line.strip()
        assert not s.startswith(("curl", "claude -p")), s


def test_exit_codes_match_cmdr_constants():
    spec = importlib.util.spec_from_file_location("cmdr_mod2", ROOT / "scripts/cmdr.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.EXIT_BAD_INPUT == 2
    table = DOC.split("## Exit codes", 1)[1].split("##", 1)[0]
    for code in "023456":
        assert re.search(rf"^\| {code} \|", table, re.M)


def test_claude_md_section():
    md = (ROOT / "CLAUDE.md").read_text()
    sec = md.split("Operating Commander from Claude Code", 1)[1][:1500]
    assert "cmdr" in sec and "commander-" in sec
    assert re.search(r"never call raw", sec, re.I) and "spawn agents" in sec


def test_skills_call_cmdr_first_and_label_fallback():
    for name, txt in SKILLS.items():
        body = txt.split("---", 2)[-1]
        assert "cmdr" in body, name
        first_cmdr = body.index("cmdr")
        m = re.search(r"/api/|curl ", body)
        if m:
            assert first_cmdr < m.start(), name
            assert re.search(r"fallback", body, re.I), name


def test_autopilot_starts_queue_and_survives_close_and_never_dispatches():
    t = SKILLS["autopilot"]
    assert "cmdr overnight start" in t
    assert re.search(r"continues if Claude Code closes", t)
    assert re.search(r"only monitor", t)
    for line in t.splitlines():
        s = line.strip()
        assert not s.startswith(("claude -p", "cmdr dispatch")), s


def test_agent_guide_consistent():
    g = (ROOT / "docs/agent-guide.md").read_text()
    assert "cmdr overnight start" in g and "cmdr.md" in g
    assert "cmdr retry" in g and "cmdr finish" in g
