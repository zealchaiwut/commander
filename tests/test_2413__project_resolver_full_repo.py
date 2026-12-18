"""Issue #2413: resolver matches full owner/repo; ambiguous slugs rejected."""
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))

import project_resolver as pr  # noqa: E402

PROJECTS = [
    {"repo": "zealchaiwut/commander"},
    {"repo": "zealchaiwut/perf-coach"},
]
COLLIDING = PROJECTS + [{"repo": "other/commander"}]


@pytest.fixture
def projs():
    with patch("projects.load_projects", return_value=PROJECTS):
        yield


@pytest.fixture
def colliding():
    with patch("projects.load_projects", return_value=COLLIDING):
        yield


@pytest.mark.parametrize("fn", [pr.resolve_project_path, pr.resolve_project_repo, pr.split_project])
def test_owner_mismatch_404(projs, fn):
    with pytest.raises(HTTPException) as e:
        fn("wrongowner/commander")
    assert e.value.status_code == 404


def test_full_repo_and_unambiguous_slug_resolve(projs):
    assert pr.resolve_project_repo("ZealChaiwut/Commander") == "zealchaiwut/commander"
    assert pr.resolve_project_repo("commander") == "zealchaiwut/commander"
    assert pr.split_project("commander") == ("zealchaiwut", "commander")


def test_slug_collision_409(colliding):
    for fn in (pr.resolve_project_path, pr.resolve_project_repo):
        with pytest.raises(HTTPException) as e:
            fn("commander")
        assert e.value.status_code == 409


def test_full_repo_disambiguates_collision(colliding):
    assert pr.resolve_project_repo("other/commander") == "other/commander"
    assert pr.resolve_project_repo("zealchaiwut/commander") == "zealchaiwut/commander"


def test_docs_service_uses_resolver(colliding, tmp_path):
    from routers import docs_service

    clone = tmp_path / "commander" / "uat"
    (clone / ".git").mkdir(parents=True)
    with patch.object(docs_service, "_PROJECTS_BASE", tmp_path):
        with pytest.raises(HTTPException) as e:
            docs_service.resolve_clone_root("commander")
        assert e.value.status_code == 409
        with pytest.raises(HTTPException) as e:
            docs_service.resolve_clone_root("evil/commander")
        assert e.value.status_code == 404
        assert docs_service.resolve_clone_root("zealchaiwut/commander") == clone
