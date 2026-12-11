"""Per-ticket test selection (issue #2707).

The per-ticket tester used to run the full suite (21-44 min per L ticket in
Sprint 1033). It now runs only:

  * the ticket's AC tests — test files the branch itself adds or changes, and
  * tests affected by the changed source files, found through the code graph
    (``TESTED_BY`` edges) and, per file the graph knows nothing about, the
    naming convention ``foo.py`` -> ``test_foo.py`` / ``test_foo__*.py``.

The full suite and the baseline gate run once, at sprint wrap-up
(``dispatch_runner._gate_sprint_pr``).
"""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

GRAPH_RELPATH = Path(".code-review-graph") / "graph.db"
_TEST_FILE = re.compile(r"(^|/)(test_[^/]*|[^/]*_test)\.py$")


def is_test_file(path: str) -> bool:
    return bool(_TEST_FILE.search(path))


@dataclass
class Selection:
    ac_tests: list[str] = field(default_factory=list)
    graph_tests: list[str] = field(default_factory=list)
    naming_tests: list[str] = field(default_factory=list)

    @property
    def affected_empty(self) -> bool:
        return not (self.graph_tests or self.naming_tests)

    @property
    def selected(self) -> list[str]:
        out: list[str] = []
        for t in (*self.ac_tests, *self.graph_tests, *self.naming_tests):
            if t not in out:
                out.append(t)
        return out

    def log_lines(self) -> list[str]:
        lines = [
            f"Tester selection: {len(self.selected)} test file(s) "
            f"(AC={len(self.ac_tests)}, graph={len(self.graph_tests)}, "
            f"naming={len(self.naming_tests)})"
        ]
        if self.affected_empty:
            lines.append("Affected test set was empty — running AC tests only.")
        lines.extend(f"  - {t}" for t in self.selected)
        return lines

    def to_dict(self) -> dict:
        return {
            "selected": self.selected,
            "ac_tests": self.ac_tests,
            "graph_tests": self.graph_tests,
            "naming_tests": self.naming_tests,
            "affected_empty": self.affected_empty,
        }


def _abs_to_rel(path: str, repo_root: Path) -> Optional[str]:
    """Map a graph file path (possibly absolute, from another clone) into repo_root."""
    p = Path(path)
    if not p.is_absolute():
        return path if (repo_root / path).is_file() else None
    parts = p.parts
    for i in range(1, len(parts)):
        cand = Path(*parts[i:])
        if (repo_root / cand).is_file():
            return cand.as_posix()
    return None


def graph_tests_for(
    changed_file: str, repo_root: Path, graph_db: Optional[Path] = None
) -> list[str]:
    """Test files the code graph links to ``changed_file`` via TESTED_BY edges."""
    db = graph_db or (repo_root / GRAPH_RELPATH)
    if not Path(db).is_file():
        return []
    like = "%/" + changed_file.replace("\\", "/").replace("%", r"\%").replace("_", r"\_") + "::%"
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "SELECT DISTINCT target_qualified FROM edges "
                "WHERE kind='TESTED_BY' AND source_qualified LIKE ? ESCAPE '\\'",
                (like,),
            ).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []
    found: list[str] = []
    for (target,) in rows:
        rel = _abs_to_rel(str(target).split("::", 1)[0], repo_root)
        if rel and rel not in found:
            found.append(rel)
    return found


def naming_tests_for(changed_file: str, repo_root: Path) -> list[str]:
    """``foo.py`` -> ``test_foo.py`` / ``test_foo__*.py`` under any tests/ dir."""
    stem = Path(changed_file).stem
    found: set[str] = set()
    for pattern in (f"test_{stem}.py", f"test_{stem}__*.py"):
        for hit in repo_root.glob(f"**/tests/**/{pattern}"):
            if "node_modules" in hit.parts or "venv" in hit.parts:
                continue
            found.add(hit.relative_to(repo_root).as_posix())
    return sorted(found)


def select_tests(
    changed_files: Iterable[str],
    repo_root: Path,
    *,
    graph_db: Optional[Path] = None,
) -> Selection:
    """Select the tests a ticket's tester should run. Never the full suite."""
    sel = Selection()
    for f in sorted(set(changed_files)):
        if is_test_file(f):
            if (repo_root / f).is_file() and f not in sel.ac_tests:
                sel.ac_tests.append(f)
            continue
        if not f.endswith(".py"):
            continue
        hits = graph_tests_for(f, repo_root, graph_db)
        if hits:
            for h in hits:
                if h not in sel.graph_tests:
                    sel.graph_tests.append(h)
            continue
        for h in naming_tests_for(f, repo_root):
            if h not in sel.naming_tests:
                sel.naming_tests.append(h)
    return sel


def write_selection(path: Path, issue: int, sel: Selection, seconds: Optional[float] = None) -> None:
    """Record the selected tests (and tester seconds) for run telemetry."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"issue": issue, **sel.to_dict(), "tester_seconds": seconds}
    path.write_text(json.dumps(data, indent=2))


def selection_path(repo_root: Path, issue: int) -> Path:
    return repo_root / ".commander" / "runtime" / f"tester-selection-{issue}.json"


def load_selection(repo_root: Path, issue: int) -> Optional[dict]:
    try:
        return json.loads(selection_path(repo_root, issue).read_text())
    except (OSError, ValueError):
        return None
