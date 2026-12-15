# Personal Agentic Assistant

A local-first desktop-style assistant with a FastAPI backend, Streamlit interface,
SQLite session memory, and OpenRouter model support.

## Requirements

- Python 3.11 or newer
- [UV](https://docs.astral.sh/uv/)
- An OpenRouter API key for chat completion

## Setup

```powershell
uv sync
Copy-Item .env.example .env
```

Set `ASSISTANT_OPENROUTER_API_KEY` in `.env`, or enter a key in the UI settings.
Keys entered in the UI stay in backend process memory and are not written to SQLite.
The model selection and chat history are stored locally under `data/memory/session/`.
After changing the model or entering a key in the UI, select **Apply settings** before
sending a message. Provider errors are shown in the chat with the upstream status
and a sanitized explanation; never share your API key when reporting an error.

## Run

Start the backend in one terminal:

```powershell
uv run uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Start the UI in another terminal:

```powershell
uv run streamlit run frontend/app.py
```

Run the Phase 1 tests:

```powershell
uv run pytest
```

The backend listens only on localhost. This phase implements session persistence,
model selection, and basic OpenRouter chat; Gmail, Drive, document retrieval, and
agent tool orchestration are not implemented yet.
