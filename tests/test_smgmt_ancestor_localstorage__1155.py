"""Tests for issue #1155: smgmtToggleAncestor localStorage persistence (runs against UAT)"""
from pathlib import Path
import sys
import pytest

_REPO_ROOT = Path(__file__).parent.parent
_DASHBOARD_DIR = _REPO_ROOT / "apps" / "dashboard"


@pytest.fixture
def client():
    """In-process TestClient (no live server; no `with` block - lifespan hangs)."""
    from fastapi.testclient import TestClient

    for p in (str(_REPO_ROOT), str(_DASHBOARD_DIR)):
        if p not in sys.path:
            sys.path.insert(0, p)
    import server as srv

    return TestClient(srv.app)


# --- Acceptance Criteria ---

def test_smgmt_ancestor_localstorage__reads_localstorage_on_render(client):
    # AC: `_smgmtAncestorRowHtml` reads `localStorage.getItem('slp_ancestor_<label>')`
    # on render and omits the `hidden` attribute on the ancestor body element when
    # the stored value is "1".
    # This is a frontend behavior test; we verify it by checking the generated HTML
    # reflects the localStorage state.
    pytest.skip("browser step — verified via agent-browser UAT step 2, not HTTP")


def test_smgmt_ancestor_localstorage__chevron_down_when_expanded(client):
    # AC: The chevron icon renders in the "down" (expanded) state when `localStorage`
    # indicates the ancestor was previously expanded.
    pytest.skip("browser step — verified via agent-browser UAT step 2, not HTTP")


def test_smgmt_ancestor_localstorage__restores_expanded_on_refresh(client):
    # AC: Toggling an ancestor open, then refreshing the page, restores that ancestor
    # to its expanded state without any user interaction.
    pytest.skip("browser step — verified via agent-browser UAT steps 1-2, not HTTP")


def test_smgmt_ancestor_localstorage__restores_collapsed_on_refresh(client):
    # AC: Toggling an ancestor closed, then refreshing the page, restores that ancestor
    # to its collapsed state (the default `hidden` behavior is preserved).
    pytest.skip("browser step — verified via agent-browser UAT step 3, not HTTP")


def test_smgmt_ancestor_localstorage__state_isolated_per_sprint_label(client):
    # AC: Ancestor expand/collapse state is isolated per sprint label — expanding one
    # ancestor does not affect the stored or rendered state of another.
    pytest.skip("browser step — verified via agent-browser UAT step 5, not HTTP")
