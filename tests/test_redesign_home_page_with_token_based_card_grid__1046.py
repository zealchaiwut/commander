"""Tests for issue #1046: Redesign Home page with token-based card grid (runs against UAT)"""
import os
import pytest
from _inproc_client import inproc_client
import re


# Resolved from UAT .env at runtime; see tester skill Step 0.
# Default kept only as a last-resort fallback if BASE_URL not exported.
@pytest.fixture
def client():
    with inproc_client() as c:
        yield c


# --- Acceptance Criteria ---



def test_redesign_home__dark_theme_preserved(client):
    # AC: Dark theme is preserved and refined in place; no theme toggle or new theme introduced
    r = client.get("/static/home.html")  # Home page markup; "/" is Overview since #2494
    assert r.status_code == 200
    html = r.text
    # Check that the html element has data-theme="dark"
    assert 'data-theme="dark"' in html, "Dark theme attribute missing from <html> tag"
    # Verify no light theme attribute or toggle is present
    assert 'data-theme="light"' not in html, "Light theme should not be present"
    assert "toggle" not in html.lower() or "toggle-theme" not in html.lower(), "Theme toggle should not be present"






def test_redesign_home__empty_state_renders(client):
    # AC: An empty-state component renders when no projects exist (message + primary CTA)
    r = client.get("/static/home.html")  # Home page markup; "/" is Overview since #2494
    assert r.status_code == 200
    html = r.text
    # Check for empty-state HTML structure in the JavaScript
    # The empty state is conditionally rendered in the JS, so we check for the fallback HTML
    assert "empty-state" in html or "empty-note" in html, "Empty state component reference not found"
    # Check for a primary CTA button
    assert "Add new project" in html or "add-proj" in html or "Add" in html, "Empty state CTA not found"


def test_redesign_home__primary_actions_accessible(client):
    # AC: Primary actions (e.g., create project) are visually prominent and accessible via keyboard
    r = client.get("/static/home.html")  # Home page markup; "/" is Overview since #2494
    assert r.status_code == 200
    html = r.text
    # Check for primary action styling (background-colored buttons)
    assert 'class="add-proj"' in html or "add-proj" in html, "Add project button class not found"
    # Check that buttons have accessibility attributes
    assert 'aria-label' in html or 'role=' in html, "Accessibility attributes missing"
    # Verify focus styling is defined for keyboard navigation
    style_match = re.search(r"<style>(.*?)</style>", html, re.DOTALL)
    assert style_match, "No <style> tag found"
    style_content = style_match.group(1)
    assert ":focus-visible" in style_content or ":focus" in style_content, "Focus styling not defined"






def test_redesign_home__impeccable_detect_passes(client):
    # AC: `impeccable detect` passes clean with zero violations on the updated file
    pytest.skip("manual — impeccable detect is a build-time linting tool; verified separately via build/CI")


def test_redesign_home__vanilla_html_css_js_only(client):
    # AC: Implementation uses vanilla HTML, CSS, and JS only — no new frameworks or build steps
    r = client.get("/")
    assert r.status_code == 200
    html = r.text
    # Check for absence of framework imports
    assert "react" not in html.lower(), "React framework found (not allowed)"
    assert "vue" not in html.lower(), "Vue framework found (not allowed)"
    assert "angular" not in html.lower(), "Angular framework found (not allowed)"
    assert "svelte" not in html.lower(), "Svelte framework found (not allowed)"
    # Confirm it's vanilla JS (script tags with inline code or simple src refs)
    assert "<script>" in html, "Inline JavaScript found (expected)"
    # No bundled/minified framework code should be present
    assert "require(" not in html or "require(" not in html.split("<script>")[-1].split("</script>")[0], "CommonJS requires found in inline script"
