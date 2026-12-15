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
```

Create a root-level `.env` and set `ASSISTANT_OPENROUTER_API_KEY` and
`ASSISTANT_OPENROUTER_MODEL` there. Never put secrets in `.env.example`.
The UI does not collect or display API credentials or model settings. Chat history
is stored locally under `data/memory/session/`. Provider errors are shown with the
upstream status and a sanitized explanation; never share your API key when reporting
an error.

To enable Gmail, enable the Gmail API in a Google Cloud project, create a Desktop
OAuth client, and save its downloaded JSON as `credentials.json` in the project
root. The file is ignored by Git. Set `ASSISTANT_GOOGLE_OAUTH_CLIENT_FILE` in `.env`
if you store it elsewhere. Connect from the Gmail section in the app; the local
OAuth token is saved under `data/memory/session/`. Gmail access is read-only.
Email text is sent to the configured OpenRouter model when generating summaries;
the full email is displayed only after you request it in the UI.

## Run

Start the backend in one terminal:

```powershell
uv run uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Start the UI in another terminal:

```powershell
uv run streamlit run frontend/app.py
```

Run the test suite:

```powershell
uv run pytest
```

The backend listens only on localhost. Gmail browsing, label filtering, summaries,
and on-demand full email display are implemented. Google Drive browsing and
downloads are the next implementation phase.
