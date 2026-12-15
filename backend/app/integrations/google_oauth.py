from pathlib import Path

from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from oauthlib.oauth2 import OAuth2Error

GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
SCOPES = [GMAIL_READONLY_SCOPE]


class GoogleOAuthError(RuntimeError):
    pass


class GoogleOAuthNotConfiguredError(GoogleOAuthError):
    pass


class GoogleOAuthService:
    def __init__(self, client_file: Path, token_file: Path) -> None:
        self.client_file = client_file
        self.token_file = token_file

    def get_credentials(self) -> Credentials | None:
        if not self.token_file.exists():
            return None

        try:
            credentials = Credentials.from_authorized_user_file(
                str(self.token_file),
                SCOPES,
            )
        except (OSError, ValueError) as error:
            raise GoogleOAuthError(
                "The saved Google token is invalid; disconnect and reconnect Google."
            ) from error

        if credentials.expired and credentials.refresh_token:
            try:
                credentials.refresh(Request())
                self._save(credentials)
            except GoogleAuthError as error:
                raise GoogleOAuthError(
                    "Google authorization expired; reconnect your Google account."
                ) from error
        if not credentials.valid or not credentials.has_scopes(SCOPES):
            return None
        return credentials

    def connect(self) -> Credentials:
        if not self.client_file.is_file():
            raise GoogleOAuthNotConfiguredError(
                "Google OAuth credentials were not found. Set "
                "ASSISTANT_GOOGLE_OAUTH_CLIENT_FILE to your local desktop OAuth JSON."
            )
        try:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(self.client_file),
                scopes=SCOPES,
            )
        except (OSError, ValueError) as error:
            raise GoogleOAuthNotConfiguredError(
                "The Google OAuth client file is invalid; download a Desktop OAuth "
                "client JSON file and check ASSISTANT_GOOGLE_OAUTH_CLIENT_FILE."
            ) from error
        try:
            credentials = flow.run_local_server(
                host="127.0.0.1",
                port=0,
                open_browser=True,
            )
        except OAuth2Error as error:
            raise GoogleOAuthError(
                "Google authorization was denied or could not be completed."
            ) from error
        self._save(credentials)
        return credentials

    def disconnect(self) -> None:
        if self.token_file.exists():
            self.token_file.unlink()

    def _save(self, credentials: Credentials) -> None:
        self.token_file.parent.mkdir(parents=True, exist_ok=True)
        temporary_file = self.token_file.with_suffix(".tmp")
        temporary_file.write_text(credentials.to_json(), encoding="utf-8")
        temporary_file.replace(self.token_file)
