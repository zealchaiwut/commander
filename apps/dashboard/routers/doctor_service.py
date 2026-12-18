"""Service logic for the doctor router (issue #828).

Thin adapter over ``scripts/doctor.py``: imports the install-time host doctor
and returns its structured report so the dashboard renders the exact same
checks the CLI prints. Keeping a single source of truth means the button and
the command never drift apart.
"""
from __future__ import annotations

import sys as _sys
import time
from pathlib import Path

# scripts/ lives at the repo root, two levels above apps/dashboard/routers/.
_REPO_ROOT = Path(__file__).resolve().parents[3]
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in _sys.path:
    _sys.path.insert(0, str(_SCRIPTS_DIR))


# Issue #2916: the doctor report includes a paid live inference probe
# (check_claude_cli), so cache the whole report in memory for 10 minutes.
_DOCTOR_CACHE_TTL = 600.0  # seconds
_doctor_cache: "tuple[float, dict] | None" = None


def run_doctor(fresh: bool = False) -> dict:
    """Return the host doctor report, cached for ``_DOCTOR_CACHE_TTL`` seconds.

    ``fresh=True`` bypasses the cache, runs a new probe and refreshes the cache.
    Shape: ``{"ok": bool, "exit_code": int, "checks": [...], "failures": [...]}``.
    """
    global _doctor_cache
    now = time.monotonic()
    if not fresh and _doctor_cache is not None:
        ts, cached = _doctor_cache
        if now - ts < _DOCTOR_CACHE_TTL:
            return cached

    import doctor  # noqa: PLC0415 — late import so the path insert above applies

    report = doctor.run_doctor()
    _doctor_cache = (now, report)
    return report
