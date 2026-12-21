"""cmdr status --brief renders the commander-status skill block exactly.

Fixed /api/status fixture, no HTTP: Client.get/require are patched.
"""
import io
import json
import sys
import time
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cmdr  # noqa: E402

FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "api_status_brief.json").read_text())
NOW = time.strptime("2026-12-21 10:52", "%Y-%m-%d %H:%M")

EXPECTED = (
    "Commander · 10:52 · commander running sprint-1031 · overnight 2/5\n"
    "██████░░░░░░░░░ 7/17  ✓7 ✕2 ●1 ○7   elapsed 1h10m · ~1h20m left\n"
    "● #2408 tester 4m12s  Tiered local DB backups and an automated restore test\n"
    "✕ #2403 coder timed out (heartbeat) · ✕ #2405 tester 3 tests failed\n"
    "Needs you: sprint-1026 ready to merge · sprint-1024 UAT sign-off\n"
    "\n"
    "Commander · 10:52 · perf-coach idle\n"
    "✕ sprint-180 run stalled\n"
    "Needs you: #2258 needs-human\n"
    "\n"
    "Commander · 10:52 · lookout idle\n"
    "Usage: subscription 41% today · ICA 62.5% today · cap 2/2 slots busy"
)


def run(monkeypatch, *argv, data=FIXTURE):
    seen = {}

    def fake_get(self, path, params=None, raw=False):
        seen["path"], seen["params"] = path, params
        return data

    monkeypatch.setattr(cmdr.Client, "get", fake_get)
    monkeypatch.setattr(cmdr.Client, "require", lambda self, cap: None)
    monkeypatch.setattr(cmdr.time, "localtime", lambda *a: NOW)
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cmdr.main(list(argv), env={"COMMANDER_URL": "http://stub.invalid"})
    return code, out.getvalue(), seen


def test_fmt_brief_exact_block():
    assert cmdr.fmt_brief(FIXTURE, now=NOW) == EXPECTED


def test_fmt_brief_is_deterministic():
    assert cmdr.fmt_brief(FIXTURE, now=NOW) == cmdr.fmt_brief(json.loads(json.dumps(FIXTURE)), now=NOW)


def test_cli_brief_prints_block_verbatim(monkeypatch):
    code, out, seen = run(monkeypatch, "status", "--brief")
    assert code == 0
    assert out == EXPECTED + "\n"
    assert seen["path"] == "/api/status"


def test_cli_brief_project_flag_after_subcommand(monkeypatch):
    code, _, seen = run(monkeypatch, "status", "--brief", "--project", "zealchaiwut/lookout")
    assert code == 0
    assert seen["params"] == {"project": "zealchaiwut/lookout"}


def test_cli_brief_no_projects(monkeypatch):
    code, out, _ = run(monkeypatch, "status", "--brief", data={"projects": []})
    assert code == 0
    assert out == "Commander · 10:52 · no projects\n"


def test_cli_brief_watch_repeats(monkeypatch):
    calls = {"n": 0}

    def fake_sleep(_):
        calls["n"] += 1
        if calls["n"] >= 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(cmdr.time, "sleep", fake_sleep)
    code, out, _ = run(monkeypatch, "status", "--brief", "--watch", "1")
    assert code == 0
    # first poll prints the whole block; an unchanged refresh prints only its first line
    assert out == EXPECTED + "\n" + EXPECTED.split("\n", 1)[0] + "\n"


def test_skill_output_format_matches_cmdr():
    """The commander-status SKILL.md example is the real --brief output for the fixture."""
    skill = (ROOT / ".claude" / "skills" / "commander-status" / "SKILL.md").read_text()
    section = skill.split("## Output format", 1)[1]
    block = section.split("```\n", 2)[1].rstrip("\n")
    assert block == EXPECTED
