"""Autopilot policy: the validated limits and allowed repairs for a run (#3011).

One Policy object so the dashboard, API, cmdr and skills all start identical
runs. Global defaults live in settings under ``autopilot_defaults``; a run may
override any field. Unknown fields are rejected.
"""
from __future__ import annotations

import copy
import re
from datetime import datetime, timedelta
from typing import Any, Literal, Optional
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator

SETTINGS_KEY = "autopilot_defaults"
TIMEZONE = "Asia/Bangkok"

_HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Repairs(_Strict):
    L0: bool = True
    L1: bool = True
    L2: bool = True
    L3_fixer: bool = True


class Fixer(_Strict):
    max_attempts_per_failure: int = Field(1, gt=0)
    max_changed_lines: int = Field(200, gt=0)
    may_edit: list[str] = Field(
        default_factory=lambda: ["src", "tests_broken_by_ticket"]
    )
    must_not_edit: list[str] = Field(
        default_factory=lambda: [
            "other_tests",
            "acceptance_criteria",
            ".github",
            "requirements*",
            "pyproject deps",
        ]
    )


class Notify(_Strict):
    stop: bool = True
    parked: bool = True
    needs_human: bool = True
    morning_report: bool = True
    per_ticket: bool = False


class Policy(_Strict):
    stop_at: str = "07:00"  # HH:MM in Asia/Bangkok
    finish_current_step: bool = True
    max_sprints_per_queue: int = Field(10, gt=0)
    max_attempts_per_ticket: int = Field(3, gt=0)
    max_quarantines_per_queue: int = Field(20, gt=0)
    max_reverts_per_sprint: int = Field(2, gt=0)
    usage_pause_pct: int = Field(90, gt=0, le=100)
    repairs: Repairs = Field(default_factory=Repairs)
    fixer: Fixer = Field(default_factory=Fixer)
    # L2 ticket retry ladder order (#3026); steps run in this order.
    retry_ladder: list[Literal["tester_only", "whole_ticket"]] = Field(
        default_factory=lambda: ["tester_only", "whole_ticket"]
    )
    signoff_mode: Literal["morning"] = "morning"
    deploy_uat: bool = False
    notify: Notify = Field(default_factory=Notify)

    @field_validator("stop_at")
    @classmethod
    def _check_stop_at(cls, v: str) -> str:
        if not isinstance(v, str) or not _HHMM.match(v):
            raise ValueError("stop_at must be a 24h time formatted HH:MM")
        return v


def default_policy() -> Policy:
    return Policy()


def resolve_stop_at(stop_at: str, now: Optional[datetime] = None) -> datetime:
    """Return the next Asia/Bangkok occurrence of *stop_at*.

    A time earlier than (or equal to) now means tomorrow, so a stop_at that has
    already passed today is never an error and never lands in the past.
    """
    tz = ZoneInfo(TIMEZONE)
    now = now.astimezone(tz) if now else datetime.now(tz)
    hh, mm = (int(p) for p in stop_at.split(":"))
    target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return target


def _deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def get_global_defaults() -> Policy:
    """Policy built from the stored ``autopilot_defaults`` over built-in defaults."""
    from services.sprint_manager.settings_repo import get_setting

    stored = get_setting(SETTINGS_KEY) or {}
    return Policy.model_validate(_deep_merge(default_policy().model_dump(), stored))


def build_policy(overrides: Optional[dict[str, Any]] = None) -> Policy:
    """Global defaults with a run's *overrides* applied; raises ValidationError."""
    base = get_global_defaults().model_dump()
    return Policy.model_validate(_deep_merge(base, overrides or {}))
