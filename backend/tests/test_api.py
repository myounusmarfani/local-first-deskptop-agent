import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app


@pytest.fixture
def client(tmp_path) -> TestClient:
    app = create_app(
        Settings(
            openrouter_api_key="test-key",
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


def test_model_change_keeps_session_and_chat_history(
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
    updated = client.put(
        "/settings/model",
        json={"model": "openai/gpt-4.1-mini"},
    ).json()
    chat = client.post(
        "/chat",
        json={"session_id": session["id"], "message": "Hello"},
    )

    assert updated == {
        "model": "openai/gpt-4.1-mini",
        "api_key_configured": True,
    }
    assert chat.status_code == 200
    assert chat.json()["session_id"] == session["id"]
    assert client.get("/sessions").json()[0]["id"] == session["id"]
    assert [
        message["role"]
        for message in client.get(f"/sessions/{session['id']}/messages").json()
    ] == ["user", "assistant"]


def test_api_key_override_is_not_returned_by_settings(client: TestClient) -> None:
    response = client.put(
        "/settings/model",
        json={"model": "vendor/model", "api_key": "private-key"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "model": "vendor/model",
        "api_key_configured": True,
    }
    assert "private-key" not in response.text
