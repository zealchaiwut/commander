"""#2301 — brief.py has no unused logger; module still imports and routes."""
import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))


@pytest.fixture(scope="module")
def brief():
    return importlib.import_module("routers.brief")


def test_module_imports_cleanly(brief):
    assert brief.router is not None


def test_no_module_level_logger(brief):
    assert not hasattr(brief, "_log")


def test_logging_module_not_imported_into_namespace(brief):
    assert not hasattr(brief, "logging")


def test_router_still_has_routes_and_mounts(brief):
    from fastapi import FastAPI
    app = FastAPI()
    app.include_router(brief.router)
    assert len(brief.router.routes) >= 1
    assert len(app.routes) >= len(brief.router.routes)
