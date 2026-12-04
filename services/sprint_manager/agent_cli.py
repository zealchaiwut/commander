"""How Commander launches the Claude Code CLI for its agents.

Every agent subprocess (dispatch coder/tester/reviewer/documentor, BA,
estimator, triage, split-XL, sprint review, doctor) goes through these three
helpers, so the CLI, the model and the auth environment are decided in one
place.

Environment:

* ``COMMANDER_CLAUDE_BIN`` — executable to run instead of ``claude``. Must be a
  real file on PATH (or an absolute path), not a shell alias: agents are spawned
  directly, no shell rc is read. Production sets it to ``claude-ica``, a wrapper
  that points the CLI at the ICA endpoint.
* ``COMMANDER_AGENT_MODEL`` — when set, every agent uses this model regardless
  of the per-call default. For backends that serve a single model.
"""
from __future__ import annotations

import os


def claude_bin() -> str:
    """The Claude Code CLI executable agents are launched with."""
    return os.environ.get("COMMANDER_CLAUDE_BIN", "").strip() or "claude"


def agent_model(default: str) -> str:
    """The model to pass to ``--model``: the global override, else *default*."""
    return os.environ.get("COMMANDER_AGENT_MODEL", "").strip() or default


def agent_env() -> dict:
    """A copy of the environment for an agent subprocess.

    Strips ANTHROPIC_API_KEY so an unfunded key in the parent env never
    overrides the CLI's own auth (issue #2334: it surfaced as
    "Credit balance is too low"). Auth is whatever ``claude_bin()`` provides.
    The parent environment is never modified.
    """
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)
    return env
