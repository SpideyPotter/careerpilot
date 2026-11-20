import json
import pytest
from fastapi.testclient import TestClient

from careerpilot.api import app


@pytest.fixture
def client(account_client):
    return account_client[0]


@pytest.mark.parametrize("path", ["/api/session", "/api/resume/extract"])
@pytest.mark.parametrize("body", [[], None, "text", {}, {"value": 123}])
def test_invalid_body_is_validation_error(client, path, body):
    response = client.post(path, content=json.dumps(body), headers={"content-type": "application/json"})
    assert response.status_code == 422


@pytest.mark.parametrize("path,field", [
    ("/api/session", "email"),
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


def test_valid_session_body_preserves_authentication(account_client):
    client, _, _ = account_client
    assert client.get("/api/session").json() == {"signed_in": True}
    assert client.cookies["cp_account"]
    assert client.post("/api/session", json={
        "email": "unknown@example.test", "password": "wrong-password",
    }).status_code == 401
    assert client.post("/api/logout", json={}).status_code == 200
    assert client.get("/api/runs").status_code == 401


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


def test_resume_upload_preserves_safe_filename_and_can_retry(account_client, tmp_path, monkeypatch):
    import base64
    from pathlib import Path
    monkeypatch.chdir(tmp_path)
    client, store, owner = account_client
    run = store.create_run({}, user_id=owner)
    body = {'run_id': run, 'filename': '../../resume.pdf',
            'content_base64': base64.b64encode(b'%PDF-1.7 synthetic test document').decode()}
    first = client.post('/api/browser/documents/upload', json=body)
    assert first.status_code == 200
    assert client.post('/api/browser/documents/upload', json=body).json() == first.json()
    document = store.artifact_list(run)[0]['payload']
    relative = Path(document['relative_path'])
    assert document['name'] == 'resume.pdf' and len(relative.parts) == 2
    assert (tmp_path / 'data/documents' / relative).is_file()
    assert len(list((tmp_path / 'data/documents').rglob('*.pdf'))) == 1


def test_health_reports_actual_submission_mode(client, monkeypatch):
    monkeypatch.setenv('CP_ENABLE_BROWSER_SUBMIT', '0')
    assert client.get('/api/health').json()['browser_submission_enabled'] is False
    monkeypatch.setenv('CP_ENABLE_BROWSER_SUBMIT', '1')
    assert client.get('/api/health').json()['browser_submission_enabled'] is True


def test_production_session_cookie_is_secure(account_client, monkeypatch):
    monkeypatch.setenv("CP_ENV", "production")
    response = TestClient(app).post("/api/session", json={
        "email": "candidate@example.test", "password": "fixture-password",
    })
    assert response.status_code == 200
    assert "Secure" in response.headers["set-cookie"]


def test_readiness_fails_when_database_is_unavailable(monkeypatch):
    monkeypatch.setattr(app.state, "store", None, raising=False)
    client = TestClient(app, cookies={"cp_account": "previous-session"})
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/ready").status_code == 503
