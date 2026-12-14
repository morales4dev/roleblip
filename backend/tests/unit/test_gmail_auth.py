import json
import stat
from unittest.mock import Mock, patch

import pytest
from google.auth.exceptions import RefreshError

from roleblip.gmail_auth import GmailAuthorizationError, get_gmail_credentials


def test_first_authorization_persists_owner_only_token(tmp_path):
    token_path = tmp_path / ".gmail-token.json"
    credentials = Mock()
    credentials.to_json.return_value = json.dumps({"refresh_token": "local-secret"})
    flow = Mock()
    flow.run_local_server.return_value = credentials

    with patch("roleblip.gmail_auth.Credentials") as credentials_type:
        with patch("roleblip.gmail_auth.InstalledAppFlow") as flow_type:
            flow_type.from_client_secrets_file.return_value = flow

            result = get_gmail_credentials(
                client_path=tmp_path / ".gmail-client.json",
                token_path=token_path,
            )

    assert result is credentials
    flow_type.from_client_secrets_file.assert_called_once()
    flow.run_local_server.assert_called_once_with(port=0, open_browser=True)
    assert json.loads(token_path.read_text()) == {"refresh_token": "local-secret"}
    assert stat.S_IMODE(token_path.stat().st_mode) == 0o600


def test_valid_token_is_reused_without_browser_consent(tmp_path):
    token_path = tmp_path / ".gmail-token.json"
    token_path.write_text("{}")
    credentials = Mock(valid=True)

    with patch("roleblip.gmail_auth.Credentials") as credentials_type:
        with patch("roleblip.gmail_auth.InstalledAppFlow") as flow_type:
            credentials_type.from_authorized_user_file.return_value = credentials

            result = get_gmail_credentials(
                client_path=tmp_path / ".gmail-client.json",
                token_path=token_path,
            )

    assert result is credentials
    flow_type.from_client_secrets_file.assert_not_called()
    credentials.refresh.assert_not_called()


def test_refresh_failure_is_reported_without_reauthorizing(tmp_path):
    token_path = tmp_path / ".gmail-token.json"
    token_path.write_text("{}")
    credentials = Mock(valid=False, expired=True, refresh_token="refresh")
    credentials.refresh.side_effect = RefreshError("revoked")

    with patch("roleblip.gmail_auth.Credentials") as credentials_type:
        with patch("roleblip.gmail_auth.InstalledAppFlow") as flow_type:
            credentials_type.from_authorized_user_file.return_value = credentials

            with pytest.raises(GmailAuthorizationError, match="refresh"):
                get_gmail_credentials(
                    client_path=tmp_path / ".gmail-client.json",
                    token_path=token_path,
                )

    flow_type.from_client_secrets_file.assert_not_called()
