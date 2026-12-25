"""GET /api/usage/summary — token usage split by provider (subscription vs ICA).

Rows carry the ``provider`` recorded at call time (``ica``/``subscription``).
Older rows without it count as ``ica`` if ``ccproxy_profile`` is set, else
``unknown`` (reported as its own bucket, never guessed). Budgets come from the ``usage_budgets`` setting;
``pct`` is ``None`` unless a budget exists for the requested window.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException

_DASHBOARD_ROOT = Path(__file__).resolve().parent.parent
_SERVICES_ROOT = _DASHBOARD_ROOT.parent.parent / "services" / "sprint_manager"
for _p in (str(_DASHBOARD_ROOT), str(_SERVICES_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import db as _db  # noqa: E402
import settings_repo as _settings_repo  # noqa: E402
from project_resolver import _match_project, _normalise_to_slug  # noqa: E402

router = APIRouter(tags=["usage"])

VALID_WINDOWS = ("5h", "today", "7d", "30d")
_BANGKOK = ZoneInfo("Asia/Bangkok")
_PROVIDERS = ("subscription", "ica")


def window_start(window: str, now: Optional[datetime] = None) -> datetime:
    """Return the UTC start instant for *window* (``today`` = 00:00 Asia/Bangkok)."""
    now = now or datetime.now(timezone.utc)
    if window == "5h":
        return now - timedelta(hours=5)
    if window == "7d":
        return now - timedelta(days=7)
    if window == "30d":
        return now - timedelta(days=30)
    local = now.astimezone(_BANGKOK).replace(hour=0, minute=0, second=0, microsecond=0)
    return local.astimezone(timezone.utc)


def _load_budgets() -> dict:
    try:
        stored = _settings_repo.get_setting("app_config")
    except Exception:
        return {}
    budgets = stored.get("usage_budgets") if isinstance(stored, dict) else None
    return budgets if isinstance(budgets, dict) else {}


def _empty(window: str) -> dict[str, Any]:
    return {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0,
            "total": 0, "calls": 0, "budget_tokens": None, "pct": None,
            "window": window}


@router.get("/api/usage/summary")
def get_usage_summary(window: str = "today", project: Optional[str] = None):
    if window not in VALID_WINDOWS:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid window '{window}'; must be one of {', '.join(VALID_WINDOWS)}",
        )
    keys: Optional[list[str]] = None
    if project is not None:
        repo = _match_project(project).get("repo", "")  # 404 on unknown project
        keys = list({repo, _normalise_to_slug(repo)})

    since = window_start(window).strftime("%Y-%m-%dT%H:%M:%SZ")
    where = "WHERE recorded_at >= ?"
    params: list[Any] = [since]
    if keys:
        where += f" AND project IN ({','.join('?' * len(keys))})"
        params += keys
    prov = ("CASE WHEN COALESCE(TRIM(provider), '') != '' THEN TRIM(provider) "
            "WHEN COALESCE(TRIM(ccproxy_profile), '') != '' THEN 'ica' "
            "ELSE 'unknown' END")
    sums = ("COALESCE(SUM(input_tokens),0) AS i, COALESCE(SUM(output_tokens),0) AS o, "
            "COALESCE(SUM(cache_read_tokens),0) AS cr, "
            "COALESCE(SUM(cache_write_tokens),0) AS cw, COUNT(*) AS n")

    def _fold(entry: dict, r) -> None:
        entry["input"], entry["output"] = int(r["i"]), int(r["o"])
        entry["cache_read"], entry["cache_write"] = int(r["cr"]), int(r["cw"])
        entry["total"] = entry["input"] + entry["output"] + entry["cache_read"] + entry["cache_write"]
        entry["calls"] = int(r["n"])

    providers = {p: _empty(window) for p in _PROVIDERS}
    by_role: list[dict] = []
    by_project: list[dict] = []
    with _db.get_conn() as conn:
        for r in conn.execute(f"SELECT {prov} AS p, {sums} FROM token_usage {where} GROUP BY p", params):
            _fold(providers.setdefault(r["p"], _empty(window)), r)
        for r in conn.execute(
            f"SELECT {prov} AS p, COALESCE(agent_role,'unknown') AS k, {sums} "
            f"FROM token_usage {where} GROUP BY p, k ORDER BY k", params):
            e = {"provider": r["p"], "role": r["k"]}
            _fold(e, r)
            by_role.append(e)
        for r in conn.execute(
            f"SELECT {prov} AS p, project AS k, {sums} "
            f"FROM token_usage {where} GROUP BY p, k ORDER BY k", params):
            e = {"provider": r["p"], "project": r["k"]}
            _fold(e, r)
            by_project.append(e)

    budgets = _load_budgets()
    for name, entry in providers.items():
        b = budgets.get(name)
        if not isinstance(b, dict):
            continue
        tokens = b.get("tokens")
        if isinstance(tokens, bool) or not isinstance(tokens, (int, float)) or tokens <= 0:
            continue
        # A budget only applies to the window it was defined for.
        if b.get("window") == window:
            entry["budget_tokens"] = int(tokens)
            entry["pct"] = round(entry["total"] / tokens * 100, 1)
    return {"window": window, "providers": providers,
            "by_role": by_role, "by_project": by_project}
