import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app


@pytest.fixture
def client(tmp_path) -> TestClient:
    app = create_app(
        Settings(
            openrouter_api_key="test-key",
            openrouter_model="openai/gpt-4.1-mini",
            data_dir=tmp_path,
        )
    )
    return TestClient(app)


def test_health_and_session_endpoints(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}

    created = client.post("/sessions", json={"title": "Persistent chat"})
    assert created.status_code == 201
    session = created.json()

    assert client.get("/sessions").json()[0]["id"] == session["id"]
    assert client.get(f"/sessions/{session['id']}/messages").json() == []


def test_env_model_keeps_session_and_chat_history(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_complete(self, model, messages, api_key):
        assert model == "openai/gpt-4.1-mini"
        assert api_key == "test-key"
        assert messages[-1] == {"role": "user", "content": "Hello"}
        return "Hi there"

    monkeypatch.setattr(
        "backend.app.providers.openrouter.OpenRouterClient.complete",
        fake_complete,
    )
    session = client.post("/sessions", json={"title": "Keep me"}).json()
    chat = client.post(
        "/chat",
        json={"session_id": session["id"], "message": "Hello"},
    )

    assert chat.status_code == 200
    assert chat.json()["session_id"] == session["id"]
    assert client.get("/sessions").json()[0]["id"] == session["id"]
    assert [
        message["role"]
        for message in client.get(f"/sessions/{session['id']}/messages").json()
    ] == ["user", "assistant"]


def test_environment_settings_endpoint_never_returns_api_key(
    client: TestClient,
) -> None:
    response = client.get("/settings/model")

    assert response.status_code == 200
    assert response.json() == {
        "model": "openai/gpt-4.1-mini",
        "api_key_configured": True,
    }


def test_gmail_requires_local_oauth_setup_and_connection(client: TestClient) -> None:
    assert client.get("/gmail/status").json() == {"connected": False}
    assert client.get("/gmail/labels").status_code == 401

    connect = client.post("/gmail/connect")

    assert connect.status_code == 503
    assert "credentials were not found" in connect.json()["detail"]


def test_provider_error_is_reported_without_exposing_api_key(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fail_with_provider_error(self, model, messages, api_key):
        request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
        response = httpx.Response(
            401,
            json={"error": {"message": f"Invalid API key: {api_key}"}},
            request=request,
        )
        raise httpx.HTTPStatusError(
            "Unauthorized",
            request=request,
            response=response,
        )

    monkeypatch.setattr(
        "backend.app.providers.openrouter.OpenRouterClient.complete",
        fail_with_provider_error,
    )
    session = client.post("/sessions", json={"title": "Provider error"}).json()

    response = client.post(
        "/chat",
        json={"session_id": session["id"], "message": "Hello"},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "OpenRouter returned HTTP 401: Invalid API key: [redacted]"
    )
    assert "test-key" not in response.text
