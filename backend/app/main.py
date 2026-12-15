from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.routes import router
from backend.app.core.config import Settings, get_settings
from backend.app.integrations.google_oauth import GoogleOAuthService
from backend.app.memory.store import MemoryStore
from backend.app.providers.openrouter import OpenRouterClient


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()
    application = FastAPI(title="Personal Agentic Assistant")
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:8501",
            "http://127.0.0.1:8501",
        ],
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["*"],
    )
    application.state.settings = app_settings
    application.state.memory_store = MemoryStore(app_settings.database_path)
    application.state.openrouter_client = OpenRouterClient()
    application.state.google_oauth = GoogleOAuthService(
        app_settings.google_oauth_client_file,
        app_settings.google_token_path,
    )
    application.include_router(router)
    return application


app = create_app()
