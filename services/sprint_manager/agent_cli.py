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


def kill_guard_args() -> list:
    """CLI args that install the no-kill-by-name PreToolUse hook (#3079).

    ``--settings`` adds to, and does not replace, the project's own hooks, so
    every agent in every project gets the guard.
    """
    import json
    import sys
    from pathlib import Path

    hook = Path(__file__).resolve().parents[2] / "hooks" / "block_kill_by_name.py"
    cmd = f"{sys.executable} {hook}"
    settings = {"hooks": {"PreToolUse": [
        {"matcher": "Bash", "hooks": [{"type": "command", "command": cmd}]}]}}
    return ["--settings", json.dumps(settings)]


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
    # Agents run gh (issue edit, pr create). A launchd-spawned child cannot reach
    # the macOS Keychain, so without an explicit token those writes fail (#2913).
    token = resolve_gh_token()
    if token:
        env["GH_TOKEN"] = token
    return env


_GH_CLI_TOKEN: "str | None" = None  # process-lifetime cache of `gh auth token`


def resolve_gh_token() -> str:
    """The GitHub token agents should use: GH_TOKEN, GITHUB_TOKEN, else `gh auth token`.

    The CLI fallback has a 5s timeout, is cached for the life of the process
    (including failure), and yields "" when it fails.
    """
    global _GH_CLI_TOKEN
    for key in ("GH_TOKEN", "GITHUB_TOKEN"):
        val = os.environ.get(key, "").strip()
        if val:
            return val
    if _GH_CLI_TOKEN is None:
        _GH_CLI_TOKEN = ""
        try:
            import subprocess

            res = subprocess.run(["gh", "auth", "token"], capture_output=True,
                                 text=True, timeout=5)
            if res.returncode == 0:
                _GH_CLI_TOKEN = res.stdout.strip()
        except Exception:  # noqa: BLE001
            pass
    return _GH_CLI_TOKEN


def check_gh_token(repo: str, *, runner=None) -> tuple[bool, str]:
    """Fail-fast check that the agent token can edit issues on *repo* (#2913).

    Reads the token's permissions on the repo (push or triage allows
    ``gh issue edit``). Returns ``(ok, message)``.
    """
    import subprocess

    token = resolve_gh_token()
    if not token:
        return False, ("No GitHub token available for agents: set GH_TOKEN in "
                       "apps/dashboard/.env or run `gh auth login`.")
    run = runner or subprocess.run
    env = dict(os.environ, GH_TOKEN=token)
    try:
        res = run(["gh", "api", f"repos/{repo}", "--jq", ".permissions"],
                  capture_output=True, text=True, timeout=30, env=env)
    except Exception as exc:  # noqa: BLE001
        return False, f"GitHub token check for {repo} could not run: {exc}"
    if res.returncode != 0:
        return False, (f"GitHub token check failed for {repo}: cannot read the repo "
                       f"({(res.stderr or '').strip()[:200]}). Agents could not edit issue labels.")
    try:
        import json

        perms = json.loads(res.stdout or "{}")
    except ValueError:
        perms = {}
    if not (perms.get("push") or perms.get("triage") or perms.get("admin") or perms.get("maintain")):
        return False, (f"GitHub token lacks issue-edit scope on {repo} "
                       "(needs repo/issues write). Agents could not apply SIT/UAT labels.")
    return True, ""
