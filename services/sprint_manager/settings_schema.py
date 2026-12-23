"""Defines the known settings fields, their defaults, and which are secrets.

Schema rules:
  - Non-secret fields are returned as-is in GET responses.
  - Secret fields are returned as a boolean presence flag (<field>_set: bool).
  - PUT endpoints reject unknown fields (400) and secret fields (422).
  - Secret fields with "env_var" key derive their presence flag from that env var
    instead of from stored KV data.
"""
from __future__ import annotations

import os
from typing import Any

# field_name -> {"secret": bool, "default": Any, "env_var": Optional[str]}
KNOWN_FIELDS: dict[str, dict[str, Any]] = {
    # Agent model assignments
    "default_model": {"secret": False, "default": "claude-sonnet-5-5"},
    "coder_model": {"secret": False, "default": "claude-sonnet-5-5"},
    "tester_model": {"secret": False, "default": "claude-haiku-4-5"},
    "reviewer_model": {"secret": False, "default": "claude-haiku-4-5"},
    "estimator_model": {"secret": False, "default": "claude-haiku-4-5"},
    "documentor_model": {"secret": False, "default": "claude-sonnet-5-5"},
    # History tab fold size (issue #807) — number of most-recent sprints shown
    # expanded; older sprints collapse into aggregate folds of this same size.
    "history_fold_size": {"secret": False, "default": 10},
    # History ledger client cache TTL in minutes — how long the pane serves from
    # cache before a reload is needed; a manual "Refresh all" always forces one.
    "history_cache_ttl_min": {"secret": False, "default": 5},
    # Dashboard auto-refresh interval in seconds (issue #3004): 0=Off, 10, 30, 60.
    "auto_refresh_seconds": {"secret": False, "default": 30, "choices": [0, 10, 30, 60]},
    # Sprint / workflow defaults
    "sprint_duration_days": {"secret": False, "default": 14},
    # Sprint capacity budget in minutes — drives the capacity bar (issue #801)
    "sprint_budget_minutes": {"secret": False, "default": 180},
    "default_branch": {"secret": False, "default": "develop"},
    "default_branch_uat": {"secret": False, "default": "develop"},
    "default_branch_prd": {"secret": False, "default": "master"},
    "bulk_create_concurrency": {"secret": False, "default": 3},
    # Max concurrent ICA claude sessions (issue #2486); enforced 1-5 on PUT.
    "ica_max_concurrency": {"secret": False, "default": 2, "min": 1, "max": 5},
    # Minutes of silence (no output/heartbeat) before a running step is ended
    # as stalled (issue #2702).
    "stall_minutes": {"secret": False, "default": 30},
    "log_level": {"secret": False, "default": "INFO"},
    # Concurrent pipeline mode (issue #737) — on by default (1 coder + 1 tester
    # concurrent); projects can still opt out to serial dispatch.
    "pipeline_mode": {"secret": False, "default": True},
    # Warm worktree pool size (issue #1411) — number of isolated worktrees
    # pre-warmed at sprint start for concurrent coder dispatch (default 2, cap 4).
    "max_coder_slots": {"secret": False, "default": 2},
    # Estimation defaults (size → minutes table + buffer)
    "estimation_s_minutes": {"secret": False, "default": 5},
    "estimation_m_minutes": {"secret": False, "default": 15},
    "estimation_l_minutes": {"secret": False, "default": 30},
    "estimation_xl_minutes": {"secret": False, "default": 60},
    "estimation_buffer_pct": {"secret": False, "default": 20},
    "estimation_thin_ac_buffer_pct": {"secret": False, "default": 30},
    # Legacy scalar kept for backward compatibility
    "estimation_default_points": {"secret": False, "default": 3},
    # Project identity / display (per-project overrides stored via settings API)
    "display_name": {"secret": False, "default": ""},
    "icon": {"secret": False, "default": "ti-folder"},
    "color": {"secret": False, "default": "gray"},
    "tracked": {"secret": False, "default": True},
    # Per-project tester repo override (GITHUB_ISSUE_TEST_REPO equivalent)
    "tester_test_repo": {"secret": False, "default": ""},
    # Post-sprint wrap-up agents (issue #1146)
    "reviewer_enabled": {"secret": False, "default": False},
    # Coder dispatch CLI — claude-code (subscription) default; cline opt-in (issue #917)
    "coder_backend": {"secret": False, "default": "claude-code"},
    # Optional product surfaces — disabled by default; overridable via Global Settings
    # or COMMANDER_DISABLE_* env vars (env wins when set).
    "disable_sprint_signoff": {"secret": False, "default": True},
    "disable_sprint_planning": {"secret": False, "default": True},
    "disable_sprint_goal_required": {"secret": False, "default": True},
    # Token cost price map: {"model-name": {"in": price_per_1m, "out": price_per_1m}}
    # Null default means "not configured" — Cost tab hides $ column when absent.
    "price_map": {"secret": False, "default": None},
    # Usage budgets: {"subscription": {"window": "5h", "tokens": N}, "ica": {"window": "today", "tokens": N}}
    # Null default = no budget; usage pct is then null (never a made-up limit).
    "usage_budgets": {"secret": False, "default": None},
    # XL split suggestions (issue #1424) — surfaced in Run Sprint preflight modal
    # Tickets at or above this minute threshold (or sized XL) trigger a "Consider splitting" nudge.
    "xl_minute_threshold": {"secret": False, "default": 90},
    # When True, Run Sprint is blocked until all flagged tickets are split or dismissed.
    "strict_xl_gate": {"secret": False, "default": False},
    # Definition-of-Ready mode (issue #1486): off skips the check, warn surfaces gaps,
    # block enforces them. Returned in preflight metadata as dor_mode.
    "definition_of_ready_mode": {"secret": False, "default": "warn"},
    # Secrets (presence-only; values never returned)
    "github_token": {"secret": True, "default": None},
    "database_url": {"secret": True, "default": None, "env_var": "DATABASE_URL"},
}

SECRET_FIELDS: frozenset[str] = frozenset(k for k, v in KNOWN_FIELDS.items() if v["secret"])
NON_SECRET_FIELDS: frozenset[str] = frozenset(k for k, v in KNOWN_FIELDS.items() if not v["secret"])

# The single key used to store all app config in the settings table.
APP_CONFIG_KEY = "app_config"


def build_effective_response(stored: dict[str, Any]) -> dict[str, Any]:
    """Return a settings dict ready for API response.

    - Fills in defaults for any missing non-secret field.
    - Replaces each secret field with a boolean <field>_set flag.
    - For secrets with env_var, presence is derived from the environment variable.
    """
    result: dict[str, Any] = {}
    for field, meta in KNOWN_FIELDS.items():
        if meta["secret"]:
            env_var = meta.get("env_var")
            if env_var is not None:
                result[f"{field}_set"] = bool(os.environ.get(env_var, "").strip())
            else:
                result[f"{field}_set"] = field in stored and stored[field] is not None
        else:
            result[field] = stored.get(field, meta["default"])
    return result
