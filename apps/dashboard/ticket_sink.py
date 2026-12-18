"""Dry-run ticket sink (issue #2961).

With ``COMMANDER_TICKET_SINK=dry-run`` the dashboard never writes to GitHub:
issue create/edit/comment/close/reopen return a fake issue (number >= 900000,
``dry-run`` URL) recorded in ``<.commander>/dry-run-tickets.json``, and the
estimator is skipped. The default (unset) is the real GitHub path.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

ENV_VAR = "COMMANDER_TICKET_SINK"
FIRST_NUMBER = 900000
_FILENAME = "dry-run-tickets.json"
_lock = threading.Lock()


def is_dry_run() -> bool:
    return os.environ.get(ENV_VAR, "").strip().lower() == "dry-run"


def sink_path() -> Path:
    override = os.environ.get("COMMANDER_DRY_RUN_DIR")
    if override:
        d = Path(override)
        d.mkdir(parents=True, exist_ok=True)
    else:
        from services.sprint_manager.commander_paths import discover_commander_dir  # noqa: PLC0415
        d = discover_commander_dir()
    return d / _FILENAME


def _load(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def record(kind: str, **fields) -> dict:
    """Append an entry; for kind='create' allocate and return the fake issue."""
    with _lock:
        path = sink_path()
        entries = _load(path)
        number = fields.pop("number", None)
        if number is None:
            number = max([FIRST_NUMBER - 1] + [e.get("number", 0) for e in entries]) + 1
        entry = {
            "kind": kind,
            "number": number,
            "url": f"https://dry-run.invalid/issues/{number}",
            "at": datetime.now(timezone.utc).isoformat(),
            **fields,
        }
        entries.append(entry)
        path.write_text(json.dumps(entries, indent=2), encoding="utf-8")
        return entry
