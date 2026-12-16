import base64
import binascii
from collections.abc import Callable
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr
from pathlib import Path
from typing import Any

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError

from roleblip.gmail.checklist import DEFAULT_CHECKLIST_PATH, append_new_jobs
from roleblip.gmail.links import extract_job_links

ALERT_SENDER = "jobalerts-noreply@linkedin.com"
PROCESSED_LABEL_NAME = "RoleBlip-Processed"
GMAIL_SEARCH_QUERY = (
    f"from:{ALERT_SENDER} -label:{PROCESSED_LABEL_NAME}"
)


class GmailImportError(RuntimeError):
    """Raised when Gmail access or alert processing fails."""

    pass


@dataclass(frozen=True)
class GmailImportResult:
    """Summarize counts and unprocessed message IDs from one Gmail import run."""

    processed_messages: int
    added_jobs: int
    ignored_messages: int
    already_processed_messages: int
    unprocessed_message_ids: tuple[str, ...]


@dataclass
class _ImportProgress:
    diagnostic: Callable[[str], None] | None = None
    stage: str = "start"
    listed: int = 0
    fetched: int = 0
    supported: int = 0
    saved: int = 0
    labeled: int = 0
    unsupported: int = 0

    def emit(self, event: str) -> None:
        if self.diagnostic is not None:
            self.diagnostic(
                f"event={event} stage={self.stage} listed={self.listed} "
                f"fetched={self.fetched} supported={self.supported} "
                f"saved={self.saved} labeled={self.labeled} "
                f"unsupported={self.unsupported}"
            )

    def start(self, stage: str) -> None:
        self.stage = stage
        self.emit("start")


def build_gmail_service(credentials: Credentials) -> Resource:
    """Build a Gmail API v1 client authenticated with the supplied OAuth credentials."""
    return build(
        "gmail",
        "v1",
        credentials=credentials,
        cache_discovery=False,
    )


def import_linkedin_alerts(
    service: Resource,
    checklist_path: Path = DEFAULT_CHECKLIST_PATH,
    *,
    diagnostic: Callable[[str], None] | None = None,
) -> GmailImportResult:
    """Import alerts and optionally report privacy-conscious progress."""
    progress = _ImportProgress(diagnostic=diagnostic)
    try:
        result = _import_linkedin_alerts(service, checklist_path, progress)
    except GmailImportError:
        progress.emit("failed")
        raise
    progress.emit("complete")
    return result


def _import_linkedin_alerts(
    service: Resource, checklist_path: Path, progress: _ImportProgress
) -> GmailImportResult:
    processed_label_id = _ensure_processed_label(service, progress)
    message_ids = _list_unprocessed_message_ids(service, progress)
    processed_messages = 0
    added_jobs = 0
    ignored_messages = 0
    already_processed_messages = 0
    unprocessed_message_ids: list[str] = []

    for message_id in message_ids:
        progress.start("fetch_message")
        message = _execute_gmail_request(
            service.users()
            .messages()
            .get(userId="me", id=message_id, format="raw"),
            f"fetch Gmail message {message_id}",
        )
        progress.fetched += 1
        progress.emit("message_fetched")
        progress.start("parse_message")
        label_ids = message.get("labelIds", [])
        if not isinstance(label_ids, list) or not all(
            isinstance(label_id, str) for label_id in label_ids
        ):
            raise GmailImportError(f"Gmail message {message_id} returned invalid labels.")
        if processed_label_id in label_ids:
            already_processed_messages += 1
            progress.emit("already_labeled")
            continue

        raw_message = _decode_raw_message(message_id, message.get("raw"))
        parsed_message = BytesParser(policy=policy.default).parsebytes(raw_message)
        sender = parseaddr(str(parsed_message.get("From", "")))[1].casefold()
        if sender != ALERT_SENDER:
            ignored_messages += 1
            progress.emit("ignored_sender")
            continue

        progress.start("extract_links")
        job_links = extract_job_links(raw_message, diagnostic=progress.diagnostic)
        if not job_links:
            unprocessed_message_ids.append(message_id)
            progress.unsupported += 1
            progress.emit("no_supported_links")
            continue
        progress.supported += 1
        progress.emit("supported_links_found")

        progress.start("save_jobs")
        try:
            newly_added = append_new_jobs(checklist_path, job_links)
        except (OSError, ValueError) as exc:
            raise GmailImportError(
                f"Could not save jobs from Gmail message {message_id}."
            ) from exc
        added_jobs += newly_added
        progress.saved += newly_added
        progress.emit("jobs_saved")

        progress.start("label_message")
        _execute_gmail_request(
            service.users()
            .messages()
            .modify(
                userId="me",
                id=message_id,
                body={"addLabelIds": [processed_label_id]},
            ),
            f"apply the processed label to Gmail message {message_id}",
        )
        processed_messages += 1
        progress.labeled += 1
        progress.emit("message_labeled")

    return GmailImportResult(
        processed_messages=processed_messages,
        added_jobs=added_jobs,
        ignored_messages=ignored_messages,
        already_processed_messages=already_processed_messages,
        unprocessed_message_ids=tuple(unprocessed_message_ids),
    )


def _ensure_processed_label(service: Resource, progress: _ImportProgress) -> str:
    progress.start("list_labels")
    labels_response = _execute_gmail_request(
        service.users().labels().list(userId="me"),
        "list Gmail labels",
    )
    labels = labels_response.get("labels")
    if not isinstance(labels, list):
        raise GmailImportError("Gmail returned an invalid labels list.")
    for label in labels:
        if not isinstance(label, dict) or label.get("name") != PROCESSED_LABEL_NAME:
            continue
        label_id = label.get("id")
        if isinstance(label_id, str):
            return label_id
        raise GmailImportError("The processed Gmail label has no ID.")

    progress.start("create_label")
    created_label = _execute_gmail_request(
        service.users()
        .labels()
        .create(
            userId="me",
            body={
                "name": PROCESSED_LABEL_NAME,
                "labelListVisibility": "labelShow",
                "messageListVisibility": "show",
            },
        ),
        "create the processed Gmail label",
    )
    label_id = created_label.get("id")
    if not isinstance(label_id, str):
        raise GmailImportError("Gmail did not return an ID for the processed label.")
    return label_id


def _list_unprocessed_message_ids(
    service: Resource, progress: _ImportProgress
) -> list[str]:
    message_ids: list[str] = []
    seen_message_ids: set[str] = set()
    seen_page_tokens: set[str] = set()
    page_token: str | None = None

    while True:
        progress.start("list_messages")
        request_arguments: dict[str, str] = {
            "userId": "me",
            "q": GMAIL_SEARCH_QUERY,
        }
        if page_token is not None:
            request_arguments["pageToken"] = page_token
        response = _execute_gmail_request(
            service.users().messages().list(**request_arguments),
            "list unprocessed LinkedIn alert messages",
        )
        messages = response.get("messages", [])
        if not isinstance(messages, list):
            raise GmailImportError("Gmail returned an invalid messages list.")
        for message in messages:
            if not isinstance(message, dict):
                raise GmailImportError("Gmail returned an invalid message entry.")
            message_id = message.get("id")
            if not isinstance(message_id, str):
                raise GmailImportError("Gmail returned a message without an ID.")
            if message_id not in seen_message_ids:
                seen_message_ids.add(message_id)
                message_ids.append(message_id)
                progress.listed += 1

        progress.emit("page_listed")

        next_page_token = response.get("nextPageToken")
        if next_page_token is None:
            return message_ids
        if not isinstance(next_page_token, str) or next_page_token in seen_page_tokens:
            raise GmailImportError("Gmail returned an invalid pagination token.")
        seen_page_tokens.add(next_page_token)
        page_token = next_page_token


def _decode_raw_message(message_id: str, raw_message: object) -> bytes:
    if not isinstance(raw_message, str):
        raise GmailImportError(f"Gmail message {message_id} did not include raw content.")
    padded_message = raw_message + "=" * (-len(raw_message) % 4)
    try:
        return base64.b64decode(padded_message, altchars=b"-_", validate=True)
    except (binascii.Error, ValueError) as exc:
        raise GmailImportError(
            f"Gmail message {message_id} contained invalid encoded content."
        ) from exc


def _execute_gmail_request(request: Any, action: str) -> dict[str, Any]:
    try:
        response = request.execute()
    except HttpError as exc:
        raise GmailImportError(f"Could not {action}: {exc}") from exc
    if not isinstance(response, dict):
        raise GmailImportError(f"Gmail returned an invalid response while trying to {action}.")
    return response
