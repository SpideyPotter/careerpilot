import json
import pytest
from fastapi.testclient import TestClient

from careerpilot.api import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("CP_API_TOKEN", raising=False)
    # Validation tests do not need the database or background agent worker.
    return TestClient(app)


@pytest.mark.parametrize("path,field", [
    ("/api/session", "token"),
    ("/api/resume/extract", "content_base64"),
])
@pytest.mark.parametrize("body", [[], None, "text", {}, {"value": 123}])
def test_invalid_body_is_validation_error(client, path, field, body):
    response = client.post(path, content=json.dumps(body), headers={"content-type": "application/json"})
    assert response.status_code == 422


@pytest.mark.parametrize("path,field", [
    ("/api/session", "token"),
    ("/api/resume/extract", "content_base64"),
])
def test_body_field_requires_string(client, path, field):
    assert client.post(path, json={field: 123}).status_code == 422
    assert client.post(path, content="{", headers={"content-type": "application/json"}).status_code == 422


@pytest.mark.parametrize("length", ["invalid", "-1"])
def test_invalid_content_length_is_bad_request(client, length):
    response = client.post("/api/session", content="{}", headers={
        "content-type": "application/json", "content-length": length,
    })
    assert response.status_code == 400


def test_oversized_content_length_is_rejected(client):
    response = client.post("/api/session", content="{}", headers={
        "content-type": "application/json", "content-length": "3000001",
    })
    assert response.status_code == 413


def test_valid_session_body_preserves_authentication(client, monkeypatch):
    monkeypatch.setenv("CP_API_TOKEN", "test-token")
    assert client.post("/api/session", json={"token": "wrong"}).status_code == 401
    response = client.post("/api/session", json={"token": "test-token"})
    assert response.status_code == 200
    assert response.cookies["cp_session"] == "test-token"


def test_valid_resume_body_reaches_document_tool(client, monkeypatch):
    async def fake_call(server, tool, arguments):
        assert (server, tool, arguments) == (
            "documents", "extract_pdf_text", {"content_base64": "cGRm"},
        )
        return {"text": "Resume text"}

    monkeypatch.setattr("careerpilot.api.call_tool", fake_call)
    response = client.post("/api/resume/extract", json={"content_base64": "cGRm"})
    assert response.status_code == 200
    assert response.json() == {"text": "Resume text"}


def test_actual_oversized_body_is_rejected(client):
    response = client.post("/api/session", content=b"x" * 3_000_001,
                           headers={"content-type": "application/json", "content-length": "2"})
    assert response.status_code == 413


def test_api_responses_are_not_cached(client):
    assert client.get("/api/health").headers["cache-control"] == "no-store"


def test_production_session_cookie_is_secure(client, monkeypatch):
    monkeypatch.setenv("CP_ENV", "production")
    monkeypatch.setenv("CP_API_TOKEN", "a" * 32)
    response = client.post("/api/session", json={"token": "a" * 32})
    assert "Secure" in response.headers["set-cookie"]


def test_readiness_fails_when_database_is_unavailable(client):
    assert client.get("/api/ready").status_code == 503
