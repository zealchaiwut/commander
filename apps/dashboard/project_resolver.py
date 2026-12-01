"""Canonical ``project=`` resolution utility (issue #2064).

Contract
--------
The canonical format for the ``project=`` query parameter across all Commander
API endpoints is **``owner/repo``** — e.g. ``zealchaiwut/commander``.  This
matches what ``/api/home`` publishes in the ``repo`` field and is the natural
identifier used by the GitHub API.

For backwards compatibility, the bare **slug** form (e.g. ``commander``) is
also accepted and normalised centrally here — never per-endpoint.  The
normalisation rule is simple: everything up to and including the last ``/`` is
discarded for directory naming only.  Matching is done on the full
``owner/repo`` first; a bare slug matches only when exactly one tracked
project has that slug (ambiguous slugs raise 409).  ``evil/commander`` never
resolves to ``zealchaiwut/commander`` (issue #2413).

Resolution failure NEVER silently falls back to a default project.  Passing an
unrecognised ``project=`` value always raises ``HTTPException(404)``.

Public API
----------
resolve_project_path(project: str) -> Path
    Accept ``owner/repo`` or bare slug, validate against the tracked project
    list, and return ``$COMMANDER_PROJECTS_BASE/<slug>``.
    Raises HTTPException(400) for empty input.
    Raises HTTPException(404) for unknown projects, 409 for ambiguous slugs.

resolve_project_repo(project: str) -> str
    Accept ``owner/repo`` or bare slug and return the canonical ``owner/repo``
    string from the tracked project list (issue #2136).
    Raises HTTPException(400) for empty input.
    Raises HTTPException(404) for unknown projects.

split_project(project: str) -> tuple[str, str]
    Accept ``owner/repo`` or bare slug and return ``(owner, repo_name)``.
    Thin wrapper over ``resolve_project_repo`` shared by router modules
    (issue #2135 — eliminates the duplicated ``_split_project`` helper).
    Raises HTTPException(400) for empty input.
    Raises HTTPException(404) for unknown projects.
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import HTTPException

_PROJECTS_BASE = Path(os.environ.get("COMMANDER_PROJECTS_BASE", str(Path.home() / "dev")))


def _normalise_to_slug(project: str) -> str:
    """Extract the bare slug from an ``owner/repo`` or slug string."""
    stripped = project.strip()
    return stripped.split("/")[-1] if "/" in stripped else stripped


def _match_project(project: str) -> dict:
    """Return the tracked project dict matching *project*.

    ``owner/repo`` input matches the full repo path (case-insensitive); the
    owner is never discarded, so ``evil/commander`` does not resolve to
    ``zealchaiwut/commander``.  Bare-slug input falls back to slug matching
    only when exactly one tracked project has that slug.

    Raises:
        HTTPException(400): empty or blank input.
        HTTPException(404): no match.
        HTTPException(409): bare slug shared by several tracked projects.
    """
    if not project or not project.strip():
        raise HTTPException(status_code=400, detail="project= parameter is required")

    import projects as _projects  # noqa: PLC0415 — lazy to avoid circular imports at load time

    key = project.strip()
    projs = _projects.load_projects()
    if "/" in key:
        wanted = key.lower()
        matched = next((p for p in projs if p.get("repo", "").lower() == wanted), None)
        if matched is None:
            raise HTTPException(status_code=404, detail=f"Project '{project}' not found")
        return matched

    candidates = [p for p in projs if _normalise_to_slug(p.get("repo", "")).lower() == key.lower()]
    if not candidates:
        raise HTTPException(status_code=404, detail=f"Project '{project}' not found")
    if len(candidates) > 1:
        repos = ", ".join(sorted(p.get("repo", "") for p in candidates))
        raise HTTPException(
            status_code=409,
            detail=f"Project slug '{project}' is ambiguous; use owner/repo ({repos})",
        )
    return candidates[0]


def resolve_project_path(project: str) -> Path:
    """Resolve *project* (``owner/repo`` or bare slug) to its root directory.

    Returns:
        Path: ``$COMMANDER_PROJECTS_BASE/<slug>``

    Raises:
        HTTPException(400): empty/blank *project*.
        HTTPException(404): no tracked project matches (never falls back).
        HTTPException(409): bare slug is ambiguous across owners.
    """
    matched = _match_project(project)
    return _PROJECTS_BASE / _normalise_to_slug(matched.get("repo", ""))


def resolve_project_repo(project: str) -> str:
    """Resolve *project* to the canonical ``owner/repo`` string (issue #2136).

    Raises:
        HTTPException(400): empty/blank *project*.
        HTTPException(404): no tracked project matches.
        HTTPException(409): bare slug is ambiguous across owners.
    """
    return _match_project(project)["repo"]


def split_project(project: str) -> tuple[str, str]:
    """Resolve *project* (``owner/repo`` or bare slug) to ``(owner, repo_name)``.

    Shared helper for router modules — eliminates the duplicated
    ``_split_project`` one-liner (issue #2135).

    Raises:
        HTTPException(400): if *project* is empty or blank.
        HTTPException(404): if *project* does not match any tracked project.
    """
    canonical = resolve_project_repo(project)
    owner, repo_name = canonical.split("/", 1)
    return owner, repo_name
