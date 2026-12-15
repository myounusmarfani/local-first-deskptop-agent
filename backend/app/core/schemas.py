from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class HealthResponse(BaseModel):
    status: str


class SessionCreate(BaseModel):
    title: str = Field(default="New chat", min_length=1, max_length=200)


class SessionRead(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class MessageRead(BaseModel):
    id: int
    session_id: str
    role: str
    content: str
    created_at: datetime


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=20_000)
    session_id: str | None = None

    @field_validator("message")
    @classmethod
    def message_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message must not be blank")
        return value.strip()


class ChatResponse(BaseModel):
    session_id: str
    response: str
    model: str


class ModelSettingsRead(BaseModel):
    model: str
    api_key_configured: bool


class GoogleConnectionStatus(BaseModel):
    connected: bool


class GoogleConnectionResult(BaseModel):
    connected: bool


class GmailLabelRead(BaseModel):
    id: str
    name: str


class EmailSummaryRead(BaseModel):
    message_id: str
    sender: str
    subject: str
    received_at: str
    label_ids: list[str]
    theme: str
    summary: str
    key_points: list[str]


class EmailDetailRead(BaseModel):
    message_id: str
    sender: str
    subject: str
    received_at: str
    body: str
