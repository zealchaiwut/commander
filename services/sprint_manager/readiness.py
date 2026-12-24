"""One readiness object per sprint (issue #2843).

The Plan checklist, the sprint card chip, the Run button state and the
Overview attention rows all read this, so they can never disagree about
whether a sprint is ready.
"""
from __future__ import annotations

from .sizing import SIZE_TO_MINUTES

DEFAULT_BUDGET_MINUTES = 180

# Inline action offered for each failing check (key -> (type, label)).
CHECK_ACTIONS = {
    "missing-ac": ("draft_ac", "Draft AC with BA"),
    "unestimated": ("estimate", "Estimate tickets"),
    "collisions": ("move_tickets", "Move tickets"),
    "budget": ("move_tickets", "Move tickets"),
}


def _fmt_min(m: float) -> str:
    if m >= 60:
        h = round(m / 60, 1)
        return f"{int(h) if h == int(h) else h}h"
    return f"{int(m)}m"


def _plural(n: int, s: str) -> str:
    return f"{n} {s}{'' if n == 1 else 's'}"


def size_letter(raw: str | None) -> str | None:
    """'size-M' / 'm' / 'M' -> 'M'; None when not a known size."""
    if not raw:
        return None
    s = str(raw).upper().removeprefix("SIZE-")
    return s if s in SIZE_TO_MINUTES else None


def compute_readiness(
    tickets: list[dict],
    budget_minutes: int | None = None,
    collisions: int = 0,
    check_unestimated: bool = True,
) -> dict:
    """tickets: [{"number": int, "has_ac": bool, "size": str|None}]."""
    cap = budget_minutes if budget_minutes and budget_minutes > 0 else DEFAULT_BUDGET_MINUTES
    missing = [t["number"] for t in tickets if not t.get("has_ac")]
    unsized = (
        [t["number"] for t in tickets if not size_letter(t.get("size"))]
        if check_unestimated else []
    )
    total = sum(SIZE_TO_MINUTES.get(size_letter(t.get("size")) or "", 0) for t in tickets)
    over = total > cap
    checks = [
        {"key": "missing-ac", "ok": not missing, "count": len(missing), "tickets": missing,
         "text": f"{_plural(len(missing), 'ticket')} missing AC" if missing else "All tickets have AC"},
        {"key": "unestimated", "ok": not unsized, "count": len(unsized), "tickets": unsized,
         "text": f"{_plural(len(unsized), 'ticket')} not estimated" if unsized else "All tickets estimated"},
        {"key": "collisions", "ok": collisions == 0, "count": collisions, "tickets": [],
         "text": _plural(collisions, "branch collision") if collisions else "No branch collisions"},
        {"key": "budget", "ok": not over, "count": total, "tickets": [],
         "text": f"Over budget ({_fmt_min(total - cap)} over {_fmt_min(cap)})" if over
         else f"Fits budget ({_fmt_min(cap - total)} headroom)"},
    ]
    for c in checks:
        act = CHECK_ACTIONS[c["key"]]
        c["action"] = None if c["ok"] else {"type": act[0], "label": act[1]}
    failing = [c["text"] for c in checks if not c["ok"]]
    return {
        "ready": not failing,
        "checks": checks,
        "failing": failing,
        "estimate_hours": round(total / 60, 1),
        "budget_hours": round(cap / 60, 1),
        "estimate_minutes": total,
        "budget_minutes": cap,
        "ticket_count": len(tickets),
    }
