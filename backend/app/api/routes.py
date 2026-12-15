import httpx
from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from googleapiclient.errors import HttpError

from backend.app.core.schemas import (
    ChatRequest,
    ChatResponse,
    EmailDetailRead,
    EmailSummaryRead,
    GmailLabelRead,
    GoogleConnectionResult,
    GoogleConnectionStatus,
    HealthResponse,
    MessageRead,
    ModelSettingsRead,
    SessionCreate,
    SessionRead,
)
from backend.app.integrations.google_oauth import (
    GoogleOAuthError,
    GoogleOAuthNotConfiguredError,
)
from backend.app.providers.email_summary import summarize_emails
from backend.app.tools.gmail import GmailEmail, GmailLabelNotFoundError, GmailService

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/gmail/status", response_model=GoogleConnectionStatus)
def gmail_status(request: Request) -> GoogleConnectionStatus:
    try:
        connected = request.app.state.google_oauth.get_credentials() is not None
    except GoogleOAuthError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error
    return GoogleConnectionStatus(connected=connected)


@router.post("/gmail/connect", response_model=GoogleConnectionResult)
def gmail_connect(request: Request) -> GoogleConnectionResult:
    try:
        request.app.state.google_oauth.connect()
    except GoogleOAuthNotConfiguredError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except GoogleOAuthError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    return GoogleConnectionResult(connected=True)


@router.post("/gmail/disconnect", response_model=GoogleConnectionResult)
def gmail_disconnect(request: Request) -> GoogleConnectionResult:
    request.app.state.google_oauth.disconnect()
    return GoogleConnectionResult(connected=False)


@router.get("/gmail/labels", response_model=list[GmailLabelRead])
async def gmail_labels(request: Request) -> list[GmailLabelRead]:
    gmail = await run_in_threadpool(_gmail_service, request)
    try:
        labels = await run_in_threadpool(gmail.list_labels)
        return [GmailLabelRead(**label) for label in labels]
    except HttpError as error:
        raise _gmail_api_error(error) from error


@router.get("/gmail/messages", response_model=list[EmailSummaryRead])
async def gmail_messages(
    request: Request,
    label: str | None = None,
    limit: int = Query(default=10, ge=1, le=10),
) -> list[EmailSummaryRead]:
    api_key = _api_key(request)
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Configure an OpenRouter API key in the local .env file",
        )
    gmail = await run_in_threadpool(_gmail_service, request)
    try:
        emails = await run_in_threadpool(gmail.list_recent, limit, label)
    except GmailLabelNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except HttpError as error:
        raise _gmail_api_error(error) from error
    if not emails:
        return []

    model = request.app.state.settings.openrouter_model
    try:
        summaries = await summarize_emails(
            request.app.state.openrouter_client,
            model,
            api_key,
            emails,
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

    return [
        EmailSummaryRead(
            message_id=email.message_id,
            sender=email.sender,
            subject=email.subject,
            received_at=email.received_at,
            label_ids=email.label_ids,
            theme=summary.theme,
            summary=summary.summary,
            key_points=summary.key_points,
        )
        for email, summary in zip(emails, summaries, strict=True)
    ]


@router.get("/gmail/messages/{message_id}", response_model=EmailDetailRead)
async def gmail_message_detail(
    message_id: str,
    request: Request,
) -> EmailDetailRead:
    if not message_id.isalnum():
        raise HTTPException(status_code=422, detail="Invalid Gmail message id")
    gmail = await run_in_threadpool(_gmail_service, request)
    try:
        email = await run_in_threadpool(gmail.get_message, message_id)
    except HttpError as error:
        raise _gmail_api_error(error) from error
    return EmailDetailRead(
        message_id=email.message_id,
        sender=email.sender,
        subject=email.subject,
        received_at=email.received_at,
        body=email.body,
    )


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
    return ModelSettingsRead(
        model=request.app.state.settings.openrouter_model,
        api_key_configured=bool(_api_key(request)),
    )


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
    model = request.app.state.settings.openrouter_model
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
    return request.app.state.settings.openrouter_api_key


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


def _gmail_service(request: Request) -> GmailService:
    try:
        credentials = request.app.state.google_oauth.get_credentials()
    except GoogleOAuthError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Connect a Google account with Gmail read-only access first",
        )
    return GmailService(credentials)


def _gmail_api_error(error: HttpError) -> HTTPException:
    return HTTPException(
        status_code=502,
        detail=f"Gmail API request failed (HTTP {error.status_code})",
    )
