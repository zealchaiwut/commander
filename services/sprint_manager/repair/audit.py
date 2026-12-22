"""Repair audit log and undo (#3022).

Every automatic repair is a row in ``repair_actions``. Reversible kinds
(quarantine, revert, park, fixer) can be undone; undo is itself logged and
undoing twice is a no-op. Git / GitHub boundaries are injectable via ``OPS``.
"""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

KINDS = ("infra", "gate", "quarantine", "retry", "revert", "park", "fixer", "rebase")
UNDOABLE = frozenset({"quarantine", "revert", "park", "fixer"})


class NotUndoable(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _db():
    import db  # noqa: PLC0415 — dashboard module, importable in-server
    return db


def record(autopilot_id: str, project: str, sprint: str, level: str, kind: str,
           *, ticket: Optional[int] = None, detail: Optional[dict] = None,
           evidence_links: Optional[list] = None, commit_sha: Optional[str] = None, undoable: Optional[bool] = None) -> int:
    if kind not in KINDS:
        raise ValueError(f"unknown repair kind: {kind}")
    db = _db()
    with db.get_conn() as conn:
        db._create_repair_actions_table(conn)
        cur = conn.execute(
            "INSERT INTO repair_actions (autopilot_id, project, sprint, ticket, level, kind,"
            " detail, evidence_links, commit_sha, undoable, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (autopilot_id, project, sprint, ticket, level, kind,
             json.dumps(detail or {}, default=str), json.dumps(evidence_links or []),
             commit_sha, int(kind in UNDOABLE if undoable is None else undoable), _now()))
        conn.commit()
        return int(cur.lastrowid)


def _row(r) -> dict:
    d = dict(r)
    d["detail"] = json.loads(d.get("detail") or "{}")
    d["evidence_links"] = json.loads(d.get("evidence_links") or "[]")
    d["undoable"] = bool(d["undoable"])
    return d


def list_actions(autopilot_id: str, limit: int = 100, offset: int = 0) -> list:
    """Oldest first, so the newest row is last."""
    db = _db()
    with db.get_conn() as conn:
        db._create_repair_actions_table(conn)
        rows = conn.execute(
            "SELECT * FROM repair_actions WHERE autopilot_id=? ORDER BY id ASC LIMIT ? OFFSET ?",
            (autopilot_id, int(limit), int(offset))).fetchall()
    return [_row(r) for r in rows]


def count_actions(autopilot_id: str) -> int:
    db = _db()
    with db.get_conn() as conn:
        db._create_repair_actions_table(conn)
        return conn.execute("SELECT COUNT(*) FROM repair_actions WHERE autopilot_id=?",
                            (autopilot_id,)).fetchone()[0]


def get_action(action_id: int) -> Optional[dict]:
    db = _db()
    with db.get_conn() as conn:
        db._create_repair_actions_table(conn)
        r = conn.execute("SELECT * FROM repair_actions WHERE id=?", (action_id,)).fetchone()
    return _row(r) if r else None


# ── undo handlers: (action) -> commit sha or None ────────────────────────────

def _git(repo: str, *args: str) -> str:
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {(r.stdout + r.stderr).strip()}")
    return r.stdout.strip()


def _head(repo: str) -> str:
    return _git(repo, "rev-parse", "HEAD")


def undo_quarantine(a: dict) -> Optional[str]:
    """Remove the quarantined ids from the quarantine file and commit."""
    d = a["detail"]
    path, repo = Path(d["quarantine_file"]), d.get("repo_path") or str(Path(d["quarantine_file"]).parent)
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        data = {}
    for i in d.get("ids", []):
        data.pop(i, None)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    _git(repo, "add", str(path))
    _git(repo, "commit", "-m", f"chore: un-quarantine {len(d.get('ids', []))} test(s) (undo repair #{a['id']})")
    return _head(repo)


def _revert_commit(a: dict, sha: Optional[str]) -> Optional[str]:
    repo = a["detail"].get("repo_path")
    if not (repo and sha):
        raise RuntimeError("repair has no repo_path/commit to revert")
    args = ["revert", "--no-edit"]
    if _git(repo, "rev-list", "--parents", "-n", "1", sha).count(" ") > 1:
        args += ["-m", "1"]  # merge commit
    _git(repo, *args, sha)
    return _head(repo)


def undo_revert(a: dict) -> Optional[str]:
    """Re-apply the ticket's merge by reverting the revert commit."""
    return _revert_commit(a, a.get("commit_sha"))


def undo_fixer(a: dict) -> Optional[str]:
    return _revert_commit(a, a.get("commit_sha"))


def undo_park(a: dict) -> Optional[str]:
    """Move the parked ticket back to a draft sprint."""
    import github_client  # noqa: PLC0415
    d = a["detail"]
    github_client.assign_sprint_by_label(a["ticket"], d["draft_sprint"], repo_name=a["project"])
    return None


OPS: dict = {"quarantine": undo_quarantine, "revert": undo_revert,
             "park": undo_park, "fixer": undo_fixer}


def undo(action_id: int) -> dict:
    """Undo one repair. Raises KeyError (unknown) / NotUndoable. Idempotent."""
    a = get_action(action_id)
    if a is None:
        raise KeyError(action_id)
    if not a["undoable"]:
        raise NotUndoable(a["kind"])
    if a["undone_at"]:
        return {"action": a, "undone": False, "already_undone": True}
    sha = OPS[a["kind"]](a)
    db = _db()
    with db.get_conn() as conn:
        # claim atomically so a concurrent second undo is a no-op
        cur = conn.execute("UPDATE repair_actions SET undone_at=? WHERE id=? AND undone_at IS NULL",
                           (_now(), action_id))
        conn.commit()
    if cur.rowcount:
        record(a["autopilot_id"], a["project"], a["sprint"], a["level"], a["kind"],
               ticket=a["ticket"], detail={"undo_of": action_id}, commit_sha=sha, undoable=False)
    return {"action": get_action(action_id), "undone": bool(cur.rowcount), "already_undone": not cur.rowcount}
