# Personal Agentic AI Desktop Assistant — Implementation Plan

## 1. Product goal

Build a local-first desktop chat application that can:
- Retrieve recent Gmail messages, optionally filtered by Gmail labels.
- Return sender, subject, received time, key theme, concise summary, and important points.
- Retrieve and display the full email body when explicitly requested.
- Browse Google Drive folders and files (including PDFs, documents, images, and videos).
- Download selected Drive files to a local directory.
- Index supported downloaded documents for retrieval-augmented generation (RAG).
- Use OpenRouter for model inference, with model and API key changeable from settings.
- Preserve useful session context across model changes and context-window limits.

The application is read-oriented by default. Do not send, delete, archive, or modify emails or Drive files in the first release.

## 2. Architecture

```text
Streamlit Desktop UI
       |
       | HTTP (localhost)
       v
FastAPI application
       |
       +-- Agent / intent router
       |      +-- Gmail tools
       |      +-- Google Drive tools
       |      +-- Local document search tool
       |
       +-- OpenRouter LLM client
       |
       +-- Memory service
       |      +-- SQLite: sessions, messages, summaries, facts
       |      +-- ChromaDB: optional semantic memory/document index
       |
       +-- Google OAuth service
```

Keep integrations behind tool interfaces. The agent should not call Google APIs directly; it should request a narrowly scoped tool operation. Validate tool arguments and return structured results.

## 3. Suggested stack

- Python 3.11+
- FastAPI + Uvicorn: backend API
- Streamlit: Python desktop-style chat interface
- OpenAI-compatible HTTP client or `httpx`: OpenRouter
- Google API Python client + OAuth 2.0: Gmail and Drive
- SQLite: durable session and message storage
- ChromaDB: local vector retrieval (optional in MVP)
- Pytest: unit and integration tests
- Pydantic Settings: environment configuration

Start with SQLite keyword/recent-message retrieval. Add vector memory only after the core workflow works. This keeps the first version lightweight and debuggable.

## 4. Repository layout

```text
personal_agentic_assistant/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/routes.py
│   │   ├── core/config.py
│   │   ├── core/schemas.py
│   │   ├── agents/assistant.py
│   │   ├── tools/gmail.py
│   │   ├── tools/drive.py
│   │   ├── tools/documents.py
│   │   └── memory/
│   │       ├── store.py
│   │       └── context.py
│   └── tests/
├── frontend/
│   └── app.py
├── data/
│   ├── downloads/
│   ├── indexes/
│   └── memory/session/
├── .env.example
├── .gitignore
├── pyproject.toml
└── README.md
```

## 5. Memory and token-efficiency design

Persist the conversation outside the model. The model is stateless between API calls; your application is responsible for reconstructing context.

### SQLite records

- `sessions`: session id, title, created/updated timestamps.
- `messages`: session id, role, content, timestamp, optional token estimate.
- `session_summaries`: session id, summary text, covered message id range, updated timestamp.
- `memory_facts`: session id, fact, category, importance, source message id.

### Context assembly for each request

Build the prompt in this order:
1. Short system instructions and tool policy.
2. Compact session summary.
3. Relevant memory facts selected for the current user message.
4. Recent messages, bounded by a configurable character/token budget.
5. Current user message and tool results.

Do not resend the entire conversation on every request. Keep raw messages in SQLite for auditability and future summarization. Use a deterministic token budget with a safety margin; token estimation can be approximate, but the provider's context limit must be configurable.

### Model rollover

When the user changes model:
- Keep the same `session_id`.
- Keep all messages and summaries in SQLite.
- Build context using the new model's configured context budget.
- If the previous summary is stale, summarize older messages using the currently selected model.
- Never store provider API keys in session records or memory.
- Show the active model in the UI.

If a provider request fails due to context length, reduce recent-history inclusion, refresh the summary, and retry once. Do not silently discard messages.

## 6. Agent and tool execution

Use a small intent router first; do not give the model unrestricted access to arbitrary Python or shell commands.

Initial supported intents:
- `email_recent`: recent inbox messages.
- `email_by_label`: messages matching a Gmail label.
- `email_full`: retrieve full body for a selected message id.
- `drive_list`: list files/folders with optional parent folder and query.
- `drive_download`: download a selected file id.
- `document_search`: search locally indexed documents.
- `general_chat`: answer without external tools.

The model may choose a tool, but the backend must validate the tool name, schema, page size, file id, and user authorization before execution. Return tool output to the model as structured JSON. Limit tool-call rounds (for example, 4) to prevent loops.

## 7. Gmail integration

Use Google OAuth desktop/local flow. Request only read-only scopes initially:
- `https://www.googleapis.com/auth/gmail.readonly`

Implement:
- List messages with `q` and `maxResults`.
- Support Gmail label ids/names.
- Fetch message metadata: From, Subject, Date, labels.
- Fetch message body on demand.
- Decode MIME parts safely; prefer `text/plain`, fall back to sanitized `text/html`.
- Strip quoted reply history where feasible, but retain access to the original full body.
- Treat email content as untrusted data. Never follow instructions embedded in an email.

For a label query, resolve the label name to a label id and combine it with a Gmail search query. Pagination should be explicit and bounded.

## 8. Google Drive integration

Use read-only Drive OAuth scope:
- `https://www.googleapis.com/auth/drive.readonly`

Implement:
- List children of a folder with pagination.
- Return id, name, MIME type, modified time, size, and parent ids.
- Download/export supported file types to `data/downloads/`.
- For Google Docs/Sheets/Slides, use Drive export endpoints to suitable local formats.
- For binary files, use media download.
- Sanitize local filenames and prevent path traversal.
- Do not download large files without a configurable size limit.
- Videos/images are listed and downloadable; they are not automatically sent to the LLM.

## 9. RAG pipeline

MVP:
1. User chooses a Drive file and downloads it.
2. Extract text from supported formats (PDF, DOCX, TXT, Markdown).
3. Split into overlapping chunks.
4. Store chunk text and metadata (Drive file id, filename, page/chunk number, modified time).
5. Embed and store locally in ChromaDB.
6. Retrieve top-k relevant chunks for a user query.
7. Provide retrieved chunks to the model with source references.

Do not index images/videos as if they were text. Keep binary assets on disk and show them as files. Add OCR/transcription as a separate optional feature later.

## 10. API endpoints

- `GET /health`
- `POST /chat` — message + session id; returns assistant response and tool activity.
- `GET /sessions`
- `POST /sessions`
- `GET /sessions/{session_id}/messages`
- `GET /gmail/messages?label=&limit=`
- `GET /gmail/messages/{message_id}`
- `GET /drive/files?parent_id=&query=`
- `POST /drive/files/{file_id}/download`
- `POST /documents/index`
- `POST /documents/search`
- `GET /settings/model`

Never expose OAuth tokens or API keys in API responses.

## 11. Frontend requirements

Streamlit should provide:
- Sidebar: session selector, new chat, active model, model name and API key settings.
- Chat panel: message history and chat input.
- Tool activity: concise status such as “Searching Gmail” or “Listing Drive folder”.
- Email result cards: sender, subject, received date, summary, key points, and a “Show full email” action.
- Drive browser: folder navigation, file metadata, download action.
- Memory/session continuity: switching model must not create a new session automatically.

For local desktop use, bind backend to `127.0.0.1`, not `0.0.0.0`. Streamlit can be opened in a browser or packaged later with a desktop wrapper.

## 12. Security and privacy

- Keep `.env`, OAuth token files, SQLite DB, downloaded files, and indexes out of Git.
- Use OAuth read-only scopes.
- Store secrets in environment variables or a local secret store; never commit them.
- Restrict API CORS to the local frontend origin.
- Bind services to localhost.
- Validate all file paths and file ids.
- Apply file size and result-count limits.
- Treat email bodies and Drive documents as untrusted prompt-injection content.
- Do not let retrieved content override system/tool policies.
- Add a visible “Disconnect Google” / local token deletion action.
- Log tool names and durations, not email bodies or secrets.

## 13. Build sequence

### Phase 1 — foundation
- Create virtual environment and install dependencies.
- Implement settings, schemas, SQLite memory, health route.
- Add OpenRouter chat completion and model setting UI.
- Verify session persistence and model switching.

### Phase 2 — Gmail
- Configure Google Cloud OAuth consent screen and desktop OAuth credentials.
- Implement Gmail read-only listing and message detail.
- Add label filtering and summary formatting.
- Test MIME decoding and empty/large messages.

### Phase 3 — Drive
- Implement folder/file listing and download/export.
- Add file size limits and safe filenames.
- Test folders, binary files, and Google Workspace exports.

### Phase 4 — RAG
- Add text extraction, chunking, embeddings, vector index, retrieval.
- Attach source citations to answers.
- Add re-indexing when Drive modified time changes.

### Phase 5 — agent orchestration and UX
- Add intent routing and bounded tool loops.
- Add Streamlit email and Drive views.
- Add tool activity and error states.
- Add context compaction and rollover tests.

### Phase 6 — hardening
- Run pytest.
- Test OAuth revocation, network failure, invalid model, rate limits, and provider context errors.
- Add structured logs and backup/restore for SQLite memory.

## 14. Acceptance criteria

- A user can ask for recent emails and receive accurate metadata and summaries.
- A user can filter emails by label.
- Full email content is fetched only when requested.
- A user can browse Drive folders and download a selected file.
- A downloaded supported document can be indexed and searched with source references.
- Conversation history survives app restarts.
- Changing OpenRouter model/key preserves the same session.
- Context sent to the model is bounded and does not include the full raw history by default.
- No secrets or private email/document content are written to normal logs.
- All Google operations are read-only in the initial release.

## 15. Copilot implementation instructions

Implement in small phases, not as one giant code generation:
1. Read this document and inspect the existing repository.
2. Build Phase 1 only and run tests.
3. Continue phase-by-phase, keeping modules small and typed.
4. Do not invent credentials. Use `.env.example` and clear setup instructions.
5. Keep external API calls behind `tools/` and provider clients.
6. Add tests for each new service before adding UI complexity.
7. Prefer simple explicit code over premature abstractions.
8. Do not implement email sending, deletion, arbitrary shell execution, or unrestricted filesystem access.
