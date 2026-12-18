"""Operator/runtime env that must never leak into a pytest run (issue #2962).

Stdlib-only so both the test conftests and the gate runners
(``services/sprint_manager/pytest_runner.py``) can import it.
"""
from __future__ import annotations

import os
from typing import Mapping

# One list for every consumer. Entries ending in "*" are prefixes.
OPERATOR_ENV_VARS: tuple[str, ...] = (
    "COMMANDER_API_TOKEN",
    "COMMANDER_REQUIRE_TOKEN",
    "COMMANDER_REQUIRE_READ_TOKEN",
    "ENVIRONMENT",
    "COMMANDER_ALLOWED_HOSTS",
    "COMMANDER_CLAUDE_BIN",
    "COMMANDER_AGENT_MODEL",
    "COMMANDER_REPORT_PATH",
    "COMMANDER_BACKUP_REPO",
    "COMMANDER_BASELINE_*",
    "COMMANDER_DISPATCH_*",
    "COMMANDER_SKIP_*",
)


def _matches(name: str) -> bool:
    for pat in OPERATOR_ENV_VARS:
        if pat.endswith("*"):
            if name.startswith(pat[:-1]):
                return True
        elif name == pat:
            return True
    return False


def scrubbed_env(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Copy of ``env`` (default ``os.environ``) without operator vars."""
    src = os.environ if env is None else env
    return {k: v for k, v in src.items() if not _matches(k)}


def scrub_os_environ() -> list[str]:
    """Remove operator vars from ``os.environ`` in place; return removed names."""
    removed = [k for k in list(os.environ) if _matches(k)]
    for k in removed:
        del os.environ[k]
    return removed
