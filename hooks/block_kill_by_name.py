#!/usr/bin/env python3
"""PreToolUse hook for dispatched agents: refuse killing processes by name (#3079).

`pkill -f "pytest tests"` in one sprint's agent matched another sprint's agent,
whose prompt sat in its command line, and killed it (exit 143). Agents may only
stop a process they started, by process id or background task id.

Reads the hook JSON on stdin. Exit 2 with a message on stderr refuses the call;
exit 0 allows it. Anything unparseable is allowed (the guard must not break
agents on unrelated tools).
"""
import json
import re
import sys

MESSAGE = (
    "Refused: do not stop processes by name (pkill, killall, or kill on a pid "
    "found with pgrep/ps/pidof). Other sprints' agents, tests and servers run on "
    "this machine and a name match can kill them. Stop only a process you "
    "started: keep its pid (`cmd & pid=$!; kill $pid`) or stop the background "
    "task by its task id."
)

_BOUNDARY = r"(?:^|[;&|(`\s]|\$\()"
_PATTERNS = [
    re.compile(_BOUNDARY + r"(?:pkill|killall)(?:\s|$)"),
    re.compile(_BOUNDARY + r"(?:sudo\s+)?kill(?:all)?\b[^\n;&|]*(?:\$\(|`)\s*(?:pgrep|pidof|ps|lsof)\b"),
    re.compile(r"\b(?:pgrep|pidof)\b[^\n]*\|\s*(?:xargs\s+)?(?:sudo\s+)?kill\b"),
    re.compile(r"\bps\b[^\n]*\|[^\n]*\bxargs\s+(?:sudo\s+)?kill\b"),
    re.compile(r"\bgrep\b[^\n]*\|\s*(?:xargs\s+)?(?:sudo\s+)?kill\b"),
    re.compile(r"\bawk\b[^\n]*\|\s*(?:xargs\s+)?(?:sudo\s+)?kill\b"),
]


def kills_by_name(command: str) -> bool:
    return any(p.search(command or "") for p in _PATTERNS)


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:  # noqa: BLE001
        return 0
    if data.get("tool_name") != "Bash":
        return 0
    command = (data.get("tool_input") or {}).get("command", "")
    if kills_by_name(command):
        sys.stderr.write(MESSAGE + "\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
