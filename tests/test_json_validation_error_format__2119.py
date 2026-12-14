"""Tests for issue #2119: JSON create-ticket 422 leaks raw pydantic ValidationError repr (in-process TestClient)"""
import pytest

@pytest.fixture
def gh_double(monkeypatch):
    """In-process GitHub double (issue #2883): no gh call, no estimator, no network."""
    import server
    created = []

    def fake_create_issue(title, body="", labels=None, repo_name=None, milestone=None):
        created.append({"title": title, "labels": labels, "repo": repo_name})
        return 4242, "https://github.com/example/repo/issues/4242"

    monkeypatch.setattr(server.github_client, "create_issue", fake_create_issue)
    monkeypatch.setattr(server.github_client, "get_repo_for_operation", lambda p=None: None)
    monkeypatch.setattr(server.github_client, "invalidate", lambda *a, **k: None)
    monkeypatch.setattr(server, "_run_estimator_for_issue", lambda *a, **k: None)
    return created


@pytest.fixture
def client(gh_double):
    from fastapi.testclient import TestClient
    import server
    # No `with` block: lifespan/startup does not run.
    return TestClient(server.app, raise_server_exceptions=False)


# --- Acceptance Criteria ---

def test_json_validation_error_format__returns_formatted_detail(client):
    # AC: JSON validation failure returns a clean, formatted detail string instead of raw Pydantic repr
    # Send invalid JSON body (title is required, send wrong type)
    r = client.post(
        "/api/tickets/create",
        json={"title": 123, "body": "test body"},  # title must be str, not int
        headers={"Content-Type": "application/json"}
    )
    assert r.status_code == 422
    detail = r.json().get("detail", "")
    # Verify the detail is formatted, not raw Pydantic repr
    # Raw repr would contain things like "ValidationError" or "model fields"
    # Formatted version should start with "Invalid ticket body:" and contain field:msg pairs
    assert "Invalid ticket body:" in detail
    assert "title" in detail.lower()
    # Verify it does NOT contain raw Pydantic validation error markers that would leak implementation
    assert "ValidationError" not in detail
    assert "model_fields" not in detail


def test_json_validation_error_format__multiple_field_errors(client):
    # AC: Multiple validation errors are formatted consistently with field location and message
    r = client.post(
        "/api/tickets/create",
        json={"title": 123, "body": 456, "project": []},  # multiple type mismatches
        headers={"Content-Type": "application/json"}
    )
    assert r.status_code == 422
    detail = r.json().get("detail", "")
    # Verify it's formatted with the preamble
    assert "Invalid ticket body:" in detail
    # Multiple errors should be separated by semicolons
    assert ";" in detail
    # Verify no raw Pydantic repr leak
    assert "ValidationError" not in detail


def test_json_validation_error_format__missing_required_field(client):
    # AC: Missing required field validation error is formatted cleanly
    r = client.post(
        "/api/tickets/create",
        json={"body": "test"},  # missing required 'title' field
        headers={"Content-Type": "application/json"}
    )
    assert r.status_code == 422
    detail = r.json().get("detail", "")
    assert "Invalid ticket body:" in detail
    assert "title" in detail.lower()
    assert "ValidationError" not in detail
