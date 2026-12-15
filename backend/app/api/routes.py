import httpx
from fastapi import APIRouter, HTTPException, Request, status

from backend.app.core.schemas import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    MessageRead,
    ModelSettingsRead,
    ModelSettingsUpdate,
    SessionCreate,
    SessionRead,
)

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/sessions", response_model=list[SessionRead])
def list_sessions(request: Request) -> list[SessionRead]:
    return request.app.state.memory_store.get_sessions()


@router.post(
    "/sessions",
    response_model=SessionRead,
    status_code=status.HTTP_201_CREATED,
)
def create_session(payload: SessionCreate, request: Request) -> SessionRead:
    return request.app.state.memory_store.create_session(payload.title.strip())


@router.get(
    "/sessions/{session_id}/messages",
    response_model=list[MessageRead],
)
def get_session_messages(session_id: str, request: Request) -> list[MessageRead]:
    store = request.app.state.memory_store
    if not store.session_exists(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    return store.get_messages(session_id)


@router.get("/settings/model", response_model=ModelSettingsRead)
def get_model_settings(request: Request) -> ModelSettingsRead:
    model = request.app.state.memory_store.get_model(
        request.app.state.settings.openrouter_model
    )
    return ModelSettingsRead(
        model=model,
        api_key_configured=bool(_api_key(request)),
    )


@router.put("/settings/model", response_model=ModelSettingsRead)
def update_model_settings(
    payload: ModelSettingsUpdate,
    request: Request,
) -> ModelSettingsRead:
    request.app.state.memory_store.set_model(payload.model)
    if payload.api_key is not None:
        request.app.state.api_key_override = payload.api_key.strip() or None
    return get_model_settings(request)


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    store = request.app.state.memory_store
    session_id = payload.session_id
    if session_id is None:
        session_id = store.create_session().id
    elif not store.session_exists(session_id):
        raise HTTPException(status_code=404, detail="Session not found")

    api_key = _api_key(request)
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Configure an OpenRouter API key in settings or the environment",
        )

    store.add_message(session_id, "user", payload.message)
    messages = [
        {"role": message.role, "content": message.content}
        for message in store.get_messages(session_id, limit=20)
    ]
    model = store.get_model(request.app.state.settings.openrouter_model)
    try:
        response_text = await request.app.state.openrouter_client.complete(
            model=model,
            messages=messages,
            api_key=api_key,
        )
    except httpx.HTTPStatusError as error:
        raise HTTPException(
            status_code=502,
            detail=_openrouter_error_detail(error.response, api_key),
        ) from error
    except httpx.RequestError as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not reach OpenRouter ({type(error).__name__})",
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    store.add_message(session_id, "assistant", response_text)
    return ChatResponse(session_id=session_id, response=response_text, model=model)


def _api_key(request: Request) -> str | None:
    return (
        request.app.state.api_key_override
        or request.app.state.settings.openrouter_api_key
    )


def _openrouter_error_detail(response: httpx.Response, api_key: str) -> str:
    try:
        payload = response.json()
    except ValueError:
        payload = None

    error = payload.get("error") if isinstance(payload, dict) else None
    message = error.get("message") if isinstance(error, dict) else None
    if not isinstance(message, str) or not message.strip():
        return f"OpenRouter returned HTTP {response.status_code}"

    safe_message = message.replace(api_key, "[redacted]")[:500]
    return f"OpenRouter returned HTTP {response.status_code}: {safe_message}"
