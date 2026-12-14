"""#2910: run_state exposes ticket sizes and run kind for the Run tab."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from services.sprint_manager import dispatch_runner as dr  # noqa: E402


def _record(tickets):
    return {"run_id": "r1", "repo": "o/r", "status": "running", "tickets": tickets,
            "outcomes": [], "current_issue": tickets[0]}


def test_ticket_sizes_from_mirror_labels(monkeypatch):
    import db
    monkeypatch.setattr(db, "get_mirrored_issues", lambda repo: [
        {"number": 1, "labels": [{"name": "frontend"}, {"name": "size-M"}]},
        {"number": 2, "labels": ["size-XL"]},
        {"number": 3, "labels": [{"name": "bug"}]},
        {"number": 9, "labels": [{"name": "size-S"}]},
    ])
    assert dr._ticket_sizes("o/r", [1, 2, 3]) == {"1": "M", "2": "XL"}


def test_ticket_sizes_empty_on_failure(monkeypatch):
    import db
    def boom(repo):
        raise RuntimeError("x")
    monkeypatch.setattr(db, "get_mirrored_issues", boom)
    assert dr._ticket_sizes("o/r", [1]) == {}


def test_run_state_kind_dispatch_vs_overnight(tmp_path, monkeypatch):
    monkeypatch.setattr(dr, "load_run", lambda rid, root: _record([1, 2]))
    monkeypatch.setattr(dr, "_ticket_titles", lambda r, t: {})
    monkeypatch.setattr(dr, "_ticket_sizes", lambda r, t: {"1": "S"})
    monkeypatch.setattr(dr, "_COMMANDER_ROOT", tmp_path / "none")
    assert dr.run_state("r1", tmp_path)["kind"] == "dispatch"
    assert dr.run_state("r1", tmp_path)["ticket_sizes"] == {"1": "S"}
    rt = dr.runtime_dir(tmp_path)
    rt.mkdir(parents=True, exist_ok=True)
    (rt / "overnight-abc.json").write_text(json.dumps({"dispatch_run_ids": ["r1"]}))
    assert dr.run_state("r1", tmp_path)["kind"] == "overnight"
