"""CF3 L3 fixer agent (#3025).

Spawns the ``fixer`` agent for one named failure, then enforces the policy
*after* the run: a diff over ``fixer.max_changed_lines`` or touching a path in
``fixer.must_not_edit`` is rejected and git-reset, and the gate is re-run on an
accepted fix. One attempt per failure (``max_attempts_per_failure``); any
failure falls through to the next level (park). Skipped when
``repairs.L3_fixer`` is false. Uses the cheapest model the provider allows and
runs inside ``llm_slots`` so it counts toward the ICA cap and usage.
"""
from __future__ import annotations

import fnmatch
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from .culprit import Git

CHEAPEST_MODEL = "claude-haiku-4-5"
TIMEOUT_SECS = 900

# agent(prompt) -> None; runs the fixer in the repo and leaves its commit on HEAD
Agent = Callable[[str], object]
# gate() -> True when green
Gate = Callable[[], bool]


@dataclass
class FixerResult:
    fixed: bool = False
    park: bool = False          # next level: park the ticket
    skipped: bool = False
    reason: str = ""
    commit: str = ""
    changed_lines: int = 0
    action_ids: list = field(default_factory=list)


def forbidden(path: str, must_not_edit, *, allowed_tests=()) -> bool:
    """True when ``path`` is covered by a ``must_not_edit`` entry."""
    p = path[2:] if path.startswith("./") else path
    name = p.rsplit("/", 1)[-1]
    for entry in must_not_edit:
        if entry == "other_tests":
            is_test = p.startswith("tests/") or name.startswith("test_") or "/tests/" in p
            if is_test and p not in set(allowed_tests):
                return True
        elif entry == "acceptance_criteria":
            if "acceptance" in p.lower() and p.endswith(".md"):
                return True
        elif entry == "pyproject deps":
            if name == "pyproject.toml":
                return True
        elif entry.startswith(".") or "/" in entry:
            e = entry.rstrip("/")
            if p == e or p.startswith(e + "/"):
                return True
        elif fnmatch.fnmatch(name, entry) or fnmatch.fnmatch(p, entry):
            return True
    return False


def diff_stats(git: Git, base: str) -> tuple:
    """(changed line count, [paths]) between ``base`` and HEAD."""
    rc, out = git(["diff", "--numstat", f"{base}..HEAD"])
    if rc != 0:
        raise RuntimeError(f"git diff failed: {out.strip()[:200]}")
    total, paths = 0, []
    for line in out.splitlines():
        parts = line.split("\t", 2)
        if len(parts) < 3:
            continue
        a, d, path = parts
        total += (int(a) if a.isdigit() else 1) + (int(d) if d.isdigit() else 1)
        paths.append(path)
    return total, paths


def build_prompt(failure_class: str, ids, ticket_body: str, diff: str, fixer_policy) -> str:
    key = "CONFLICT_FILES" if failure_class == "merge_conflict" else "FAILING_IDS"
    return (
        "/fixer\n"
        f"FAILURE_CLASS: {failure_class}\n"
        f"{key}:\n" + "\n".join(f"- {i}" for i in ids) + "\n"
        f"MAX_CHANGED_LINES: {fixer_policy.max_changed_lines}\n"
        f"MUST_NOT_EDIT: {', '.join(fixer_policy.must_not_edit)}\n"
        f"TICKET_BODY:\n{ticket_body}\n"
        f"DIFF:\n{diff}\n"
    )


def default_agent(prompt: str, *, repo_path: str = ".") -> None:
    from services.sprint_manager import llm_slots  # noqa: PLC0415
    from services.sprint_manager.agent_cli import agent_env, agent_model, claude_bin, kill_guard_args  # noqa: PLC0415
    model = agent_model(CHEAPEST_MODEL)
    env = agent_env()
    env["CLAUDE_MODEL"] = model
    env["CLAUDE_AGENT_ROLE"] = "fixer"
    cmd = [claude_bin(), "--model", model, "--dangerously-skip-permissions",
           "--no-session-persistence", "-p", *kill_guard_args()]
    with llm_slots.gate("fixer"):
        subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=TIMEOUT_SECS,
                       env=env, cwd=repo_path)


def _default_record(*args, **kw) -> int:
    from . import audit  # noqa: PLC0415
    return audit.record(*args, **kw)


def run_fixer(
    failure_class: str,
    ids,
    *,
    policy,
    git: Git,
    gate: Gate,
    ticket_body: str = "",
    ticket: Optional[int] = None,
    repo: str = "",
    repo_path: str = ".",
    sprint: str = "",
    autopilot_id: str = "",
    allowed_tests=(),
    agent: Optional[Agent] = None,
    record: Optional[Callable[..., int]] = None,
    log: Optional[Callable[..., object]] = None,
) -> FixerResult:
    res = FixerResult()
    ids = list(dict.fromkeys(ids))
    if not policy.repairs.L3_fixer:
        res.skipped, res.reason = True, "policy repairs.L3_fixer is false"
        return res
    fp = policy.fixer
    res.park = True  # any non-success below falls to the next level

    rc, base = git(["rev-parse", "HEAD"])
    if rc != 0:
        raise RuntimeError(f"git rev-parse failed: {base.strip()[:200]}")
    base = base.strip()
    _, diff = git(["diff", "HEAD~1..HEAD"])

    def reject(reason: str) -> FixerResult:
        git(["reset", "--hard", base])
        res.reason = reason
        if log:
            log(kind="fixer", action="rejected", ok=False, reversible=False,
                ticket=ticket, reason=reason)
        return res

    # One attempt per failure: a single agent call (max_attempts_per_failure == 1).
    try:
        (agent or (lambda p: default_agent(p, repo_path=repo_path)))(
            build_prompt(failure_class, ids, ticket_body, diff, fp))
    except Exception as exc:  # noqa: BLE001 — agent failure -> park
        return reject(f"fixer agent failed: {type(exc).__name__}: {exc}")

    _, head = git(["rev-parse", "HEAD"])
    head = head.strip()
    if head == base:
        res.reason = "fixer made no commit"
        return res
    _, count = git(["rev-list", "--count", f"{base}..HEAD"])
    if count.strip() != "1":
        return reject(f"fixer made {count.strip()} commits (expected 1)")

    lines, paths = diff_stats(git, base)
    res.changed_lines = lines
    if lines > fp.max_changed_lines:
        return reject(f"diff {lines} lines exceeds max_changed_lines ({fp.max_changed_lines})")
    bad = [p for p in paths if forbidden(p, fp.must_not_edit, allowed_tests=allowed_tests)]
    if bad:
        return reject("diff touches forbidden path(s): " + ", ".join(bad))

    if not gate():
        return reject("gate still red after fixer commit")

    rec = record or _default_record
    res.action_ids.append(rec(
        autopilot_id, repo, sprint, "L3", "fixer", ticket=ticket, commit_sha=head,
        detail={"repo_path": repo_path, "failure_class": failure_class, "ids": ids,
                "changed_lines": lines, "files": paths, "base": base}))
    res.fixed, res.park, res.commit = True, False, head
    res.reason = f"fixer commit {head[:10]} ({lines} lines); gate green"
    if log:
        log(kind="fixer", action="fix", ok=True, reversible=True, ticket=ticket, commit=head)
    return res
