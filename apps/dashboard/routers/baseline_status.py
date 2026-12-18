"""baseline_status.py — which baseline file the sprint-PR gate will read (#2952)."""
from __future__ import annotations

from fastapi import APIRouter, Query

from services.sprint_manager.commander_paths import discover_commander_dir
from services.sprint_manager.merge_baseline import baseline_path, load_baseline

router = APIRouter(prefix="/api", tags=["baseline"])


def baseline_status(project: str) -> dict:
    from .docs_service import resolve_clone_root

    clone = resolve_clone_root(project)
    # Same resolution as the sprint-PR gate: discover from the clone.
    cdir = discover_commander_dir(clone)
    path = baseline_path(project, cdir)
    bl = load_baseline(project, cdir)
    if bl is None:
        return {"project": project, "path": str(path), "exists": path.exists(),
                "recorded_at": None, "failed": None, "passed": None,
                "skipped": None, "errored": None, "summary": "no baseline recorded"}
    return {
        "project": project, "path": str(path), "exists": True,
        "recorded_at": bl.recorded_at, "recorded_from_ref": bl.recorded_from_ref,
        "failed": bl.failed, "passed": bl.passed, "skipped": bl.skipped,
        "errored": bl.errored,
        "summary": f"{(bl.recorded_at or '?')[:10]} · {bl.failed} failed / "
                   f"{bl.passed} passed / {bl.errored} errors",
    }


@router.get("/baseline/status")
def get_baseline_status(project: str = Query(..., description="owner/repo")) -> dict:
    return baseline_status(project)
