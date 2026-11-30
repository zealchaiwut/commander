"""Project init input validation (repo_name pattern, projects_dir confinement)."""
import asyncio
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from routers import projects  # noqa: E402


def _call(**kw):
    return asyncio.run(projects.init_project(projects.InitProjectBody(**kw)))


@pytest.mark.parametrize("name", ["", "..", "-rf", "a/b", ".hidden", "a b", "x;y"])
def test_bad_repo_names_rejected(name):
    with pytest.raises(HTTPException) as e:
        _call(repo_name=name)
    assert e.value.status_code == 400


def test_projects_dir_outside_base_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMANDER_PROJECTS_BASE", str(tmp_path / "base"))
    monkeypatch.setattr(projects.projects_module, "load_projects", lambda: [])
    with pytest.raises(HTTPException) as e:
        _call(repo_name="okname", projects_dir="/etc")
    assert e.value.status_code == 400
    assert "projects_dir" in e.value.detail
