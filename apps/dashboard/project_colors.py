"""One colour per project: the single source for sidebar, Overview, project
header and phone (issue #3108).

Colours are hex strings. Status (running / idle / UAT) is never encoded in
a project colour; it stays in the status pill.
"""
from __future__ import annotations

import re

# Fixed colours for the known projects (keyed by repo slug), then spare colours
# handed out in order to new projects.
FIXED = {
    "commander": "#3B82F6",
    "perf-coach": "#8B5CF6",
    "lookout": "#0D9488",
    "viral-radar": "#F97316",
}
PALETTE = [
    "#3B82F6", "#8B5CF6", "#0D9488", "#F97316",
    "#EC4899", "#CA8A04", "#0891B2", "#DC2626", "#4D7C0F", "#6366F1",
]
LEGACY_NAMES = {
    "blue": "#3B82F6", "purple": "#8B5CF6", "green": "#16A34A", "amber": "#D97706",
    "red": "#DC2626", "pink": "#EC4899", "cyan": "#0891B2", "gray": "#6B7280",
}
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
FALLBACK = "#6B7280"


def to_hex(color: str | None) -> str:
    """Normalise a stored colour (legacy name or hex) to upper-case hex."""
    c = (color or "").strip()
    if _HEX.match(c):
        return c.upper()
    return LEGACY_NAMES.get(c.lower(), FALLBACK)


def slug_of(repo: str) -> str:
    return (repo or "").split("/")[-1].lower()


def next_free(used: list[str]) -> str:
    """First palette colour not in *used*; wraps round when all are taken."""
    taken = {to_hex(u) for u in used if u}
    for c in PALETTE:
        if c not in taken:
            return c
    return PALETTE[len(taken) % len(PALETTE)]


def migrate(projects: list[dict]) -> bool:
    """One-time update: give every project its own colour. Returns True if changed.

    Each entry is stamped ``color_v2`` so it runs once; a colour picked later survives.
    """
    changed = False
    todo = [p for p in projects if not p.get("color_v2")]
    for p in todo:
        fixed = FIXED.get(slug_of(p.get("repo", "")))
        if fixed:
            p["color"] = fixed
        p["color_v2"] = True
        changed = True
    for p in todo:
        if FIXED.get(slug_of(p.get("repo", ""))):
            continue
        others = [q.get("color") for q in projects if q is not p]
        mine = to_hex(p.get("color"))
        if p.get("color") and mine != FALLBACK and mine not in {to_hex(o) for o in others}:
            p["color"] = mine  # already unique
        else:
            p["color"] = next_free(others)
    return changed
