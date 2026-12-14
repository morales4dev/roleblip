import os
import tempfile
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

GMAIL_MODIFY_SCOPE = "https://www.googleapis.com/auth/gmail.modify"
REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CLIENT_PATH = REPOSITORY_ROOT / ".gmail-client.json"
DEFAULT_TOKEN_PATH = REPOSITORY_ROOT / ".gmail-token.json"


class GmailAuthorizationError(RuntimeError):
    """Raised when Gmail OAuth credentials cannot be obtained or refreshed."""

    pass


def get_gmail_credentials(
    client_path: Path = DEFAULT_CLIENT_PATH,
    token_path: Path = DEFAULT_TOKEN_PATH,
) -> Credentials:
    """Return valid Gmail credentials, obtaining consent if needed or raising on failure."""
    credentials = _load_credentials(token_path)
    if credentials is not None and credentials.valid:
        _restrict_token_permissions(token_path)
        return credentials

    if credentials is not None and credentials.refresh_token:
        try:
            credentials.refresh(Request())
        except RefreshError as exc:
            raise GmailAuthorizationError(
                "Could not refresh Gmail credentials; authorize again."
            ) from exc
    else:
        try:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(client_path), [GMAIL_MODIFY_SCOPE]
            )
            credentials = flow.run_local_server(port=0, open_browser=True)
        except (OSError, ValueError) as exc:
            raise GmailAuthorizationError(
                f"Could not authorize Gmail using {client_path}."
            ) from exc

    if not credentials.valid:
        raise GmailAuthorizationError("Gmail authorization returned invalid credentials.")

    _save_credentials(token_path, credentials)
    return credentials


def _load_credentials(token_path: Path) -> Credentials | None:
    if not token_path.exists():
        return None

    try:
        return Credentials.from_authorized_user_file(
            str(token_path), [GMAIL_MODIFY_SCOPE]
        )
    except (OSError, ValueError) as exc:
        raise GmailAuthorizationError(
            f"Could not read Gmail credentials from {token_path}."
        ) from exc


def _restrict_token_permissions(token_path: Path) -> None:
    try:
        token_path.chmod(0o600)
    except OSError as exc:
        raise GmailAuthorizationError(
            f"Could not restrict permissions on {token_path}."
        ) from exc


def _save_credentials(token_path: Path, credentials: Credentials) -> None:
    temporary_path: str | None = None
    try:
        descriptor, temporary_path = tempfile.mkstemp(
            prefix=f".{token_path.name}.", dir=token_path.parent
        )
        with os.fdopen(descriptor, "w", encoding="utf-8") as token_file:
            os.fchmod(token_file.fileno(), 0o600)
            token_file.write(credentials.to_json())
            token_file.flush()
            os.fsync(token_file.fileno())
        os.replace(temporary_path, token_path)
    except OSError as exc:
        raise GmailAuthorizationError(
            f"Could not save Gmail credentials to {token_path}."
        ) from exc
    finally:
        if temporary_path is not None and os.path.exists(temporary_path):
            os.unlink(temporary_path)
