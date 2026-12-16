import base64
from email.message import EmailMessage
from unittest.mock import Mock, patch

import pytest
from googleapiclient.errors import HttpError

from roleblip.gmail.checklist import ChecklistStorageError
from roleblip.gmail.importer import (
    GmailImportError,
    import_linkedin_alerts,
)


def _encoded_message(sender: str, body: str) -> str:
    message = EmailMessage()
    message["From"] = sender
    message.set_content(body)
    return base64.urlsafe_b64encode(message.as_bytes()).decode().rstrip("=")


def _service_with_label_and_pages(pages, messages):
    service = Mock()
    users = service.users.return_value
    users.labels.return_value.list.return_value.execute.return_value = {
        "labels": [{"id": "processed-id", "name": "RoleBlip-Processed"}]
    }
    users.messages.return_value.list.return_value.execute.side_effect = pages
    users.messages.return_value.get.return_value.execute.side_effect = messages
    users.messages.return_value.modify.return_value.execute.return_value = {}
    return service


def test_import_paginates_before_processing_and_verifies_each_sender(tmp_path):
    events = []
    service = _service_with_label_and_pages(
        [
            {"messages": [{"id": "match"}], "nextPageToken": "next"},
            {"messages": [{"id": "unrelated"}, {"id": "already-labeled"}]},
        ],
        [
            {
                "id": "match",
                "labelIds": ["INBOX"],
                "raw": _encoded_message(
                    "LinkedIn Jobs <jobalerts-noreply@linkedin.com>",
                    "https://www.linkedin.com/jobs/view/123?trackingId=test",
                ),
            },
            {
                "id": "unrelated",
                "labelIds": ["INBOX"],
                "raw": _encoded_message(
                    "person@example.com",
                    "https://www.linkedin.com/jobs/view/456",
                ),
            },
            {"id": "already-labeled", "labelIds": ["processed-id"]},
        ],
    )
    list_request = service.users.return_value.messages.return_value.list.return_value
    get_request = service.users.return_value.messages.return_value.get.return_value
    modify_request = (
        service.users.return_value.messages.return_value.modify.return_value
    )
    remaining_pages = [
        {"messages": [{"id": "match"}], "nextPageToken": "next"},
        {"messages": [{"id": "unrelated"}, {"id": "already-labeled"}]},
    ]
    remaining_messages = [
        {
            "id": "match",
            "labelIds": ["INBOX"],
            "raw": _encoded_message(
                "LinkedIn Jobs <jobalerts-noreply@linkedin.com>",
                "https://www.linkedin.com/jobs/view/123?trackingId=test",
            ),
        },
        {
            "id": "unrelated",
            "labelIds": ["INBOX"],
            "raw": _encoded_message(
                "person@example.com",
                "https://www.linkedin.com/jobs/view/456",
            ),
        },
        {"id": "already-labeled", "labelIds": ["processed-id"]},
    ]

    def list_page():
        events.append("list")
        return remaining_pages.pop(0)

    def get_message():
        events.append("get")
        return remaining_messages.pop(0)

    def modify_message():
        events.append("modify")
        return {}

    list_request.execute.side_effect = list_page
    get_request.execute.side_effect = get_message
    modify_request.execute.side_effect = modify_message

    result = import_linkedin_alerts(service, tmp_path / "jobs.md")

    assert result.processed_messages == 1
    assert result.added_jobs == 1
    assert result.ignored_messages == 1
    assert result.already_processed_messages == 1
    assert events[:2] == ["list", "list"]
    service.users.return_value.messages.return_value.modify.assert_called_once_with(
        userId="me",
        id="match",
        body={"addLabelIds": ["processed-id"]},
    )
    assert (tmp_path / "jobs.md").read_text() == (
        "- [ ] <https://www.linkedin.com/jobs/view/123?trackingId=test>\n"
    )


def test_gmail_api_errors_are_reported(tmp_path):
    service = _service_with_label_and_pages([], [])
    request = service.users.return_value.messages.return_value.list.return_value
    request.execute.side_effect = HttpError(
        Mock(status=503), b"temporary failure"
    )

    with pytest.raises(GmailImportError, match="list"):
        import_linkedin_alerts(service, tmp_path / "jobs.md")


def test_message_without_supported_links_is_reported_and_left_unlabeled(tmp_path):
    service = _service_with_label_and_pages(
        [{"messages": [{"id": "unsupported"}]}],
        [
            {
                "id": "unsupported",
                "labelIds": ["INBOX"],
                "raw": _encoded_message(
                    "jobalerts-noreply@linkedin.com", "No supported link here."
                ),
            }
        ],
    )

    result = import_linkedin_alerts(service, tmp_path / "jobs.md")

    assert result.unprocessed_message_ids == ("unsupported",)
    service.users.return_value.messages.return_value.modify.assert_not_called()
    assert not (tmp_path / "jobs.md").exists()


def test_checklist_write_failure_does_not_label_message(tmp_path):
    service = _service_with_label_and_pages(
        [{"messages": [{"id": "write-failure"}]}],
        [
            {
                "id": "write-failure",
                "labelIds": ["INBOX"],
                "raw": _encoded_message(
                    "jobalerts-noreply@linkedin.com",
                    "https://www.linkedin.com/jobs/view/123",
                ),
            }
        ],
    )

    with patch(
        "roleblip.gmail.importer.append_new_jobs",
        side_effect=ChecklistStorageError("disk full"),
    ):
        with pytest.raises(GmailImportError, match="save jobs"):
            import_linkedin_alerts(service, tmp_path / "jobs.md")

    service.users.return_value.messages.return_value.modify.assert_not_called()


def test_label_failure_can_be_retried_without_duplicate_or_reset(tmp_path):
    checklist = tmp_path / "jobs.md"
    raw_message = _encoded_message(
        "jobalerts-noreply@linkedin.com",
        "https://www.linkedin.com/jobs/view/123?trackingId=first",
    )
    first_service = _service_with_label_and_pages(
        [{"messages": [{"id": "retry"}]}],
        [{"id": "retry", "labelIds": ["INBOX"], "raw": raw_message}],
    )
    first_service.users.return_value.messages.return_value.modify.return_value.execute.side_effect = (
        HttpError(Mock(status=503), b"temporary failure")
    )

    with pytest.raises(GmailImportError, match="processed label"):
        import_linkedin_alerts(first_service, checklist)

    original = checklist.read_text()
    second_service = _service_with_label_and_pages(
        [{"messages": [{"id": "retry"}]}],
        [{"id": "retry", "labelIds": ["INBOX"], "raw": raw_message}],
    )

    result = import_linkedin_alerts(second_service, checklist)

    assert result.processed_messages == 1
    assert result.added_jobs == 0
    assert checklist.read_text() == original


def test_jobs_repeated_across_messages_are_saved_once(tmp_path):
    service = _service_with_label_and_pages(
        [{"messages": [{"id": "first"}, {"id": "second"}]}],
        [
            {
                "id": "first",
                "labelIds": ["INBOX"],
                "raw": _encoded_message(
                    "jobalerts-noreply@linkedin.com",
                    "https://www.linkedin.com/jobs/view/123?trackingId=first",
                ),
            },
            {
                "id": "second",
                "labelIds": ["INBOX"],
                "raw": _encoded_message(
                    "jobalerts-noreply@linkedin.com",
                    "https://www.linkedin.com/jobs/view/123?trackingId=second",
                ),
            },
        ],
    )

    result = import_linkedin_alerts(service, tmp_path / "jobs.md")

    assert result.processed_messages == 2
    assert result.added_jobs == 1
    assert (tmp_path / "jobs.md").read_text() == (
        "- [ ] <https://www.linkedin.com/jobs/view/123?trackingId=first>\n"
    )


def test_diagnostics_report_pagination_and_message_outcomes_without_private_data(tmp_path):
    events: list[str] = []
    job_url = "https://www.linkedin.com/jobs/view/123?trackingId=private"
    service = _service_with_label_and_pages(
        [
            {"messages": [{"id": "private-first"}], "nextPageToken": "next"},
            {"messages": [{"id": "private-second"}]},
        ],
        [
            {
                "labelIds": [],
                "raw": _encoded_message("jobalerts-noreply@linkedin.com", job_url),
            },
            {
                "labelIds": [],
                "raw": _encoded_message(
                    "jobalerts-noreply@linkedin.com", "private email body"
                ),
            },
        ],
    )

    import_linkedin_alerts(service, tmp_path / "jobs.md", diagnostic=events.append)

    assert any("event=page_listed" in event and "listed=1" in event for event in events)
    assert any("event=page_listed" in event and "listed=2" in event for event in events)
    assert any("event=no_supported_links" in event for event in events)
    assert "event=complete" in events[-1]
    for field in ("listed=2", "fetched=2", "supported=1", "saved=1", "labeled=1"):
        assert field in events[-1]
    trace = "\n".join(events)
    for secret in ("private-first", "private-second", "private email body", job_url):
        assert secret not in trace
    assert "jobalerts-noreply@linkedin.com" not in trace


def test_diagnostics_report_partial_listing_when_next_page_fails(tmp_path):
    events: list[str] = []
    service = _service_with_label_and_pages(
        [
            {"messages": [{"id": "first"}], "nextPageToken": "next"},
            HttpError(Mock(status=403), b"quota"),
        ],
        [],
    )

    with pytest.raises(GmailImportError):
        import_linkedin_alerts(service, tmp_path / "jobs.md", diagnostic=events.append)

    assert "event=failed" in events[-1]
    assert "stage=list_messages" in events[-1]
    assert "listed=1" in events[-1]
    assert "fetched=0" in events[-1]


def test_diagnostics_report_saved_progress_when_later_fetch_fails(tmp_path):
    events: list[str] = []
    checklist = tmp_path / "jobs.md"
    service = _service_with_label_and_pages(
        [{"messages": [{"id": "first"}, {"id": "failed"}]}],
        [
            {
                "labelIds": [],
                "raw": _encoded_message(
                    "jobalerts-noreply@linkedin.com",
                    "https://www.linkedin.com/jobs/view/123",
                ),
            },
            HttpError(Mock(status=403), b"quota"),
        ],
    )

    with pytest.raises(GmailImportError):
        import_linkedin_alerts(service, checklist, diagnostic=events.append)

    assert "event=failed" in events[-1]
    assert "stage=fetch_message" in events[-1]
    for field in ("listed=2", "fetched=1", "supported=1", "saved=1", "labeled=1"):
        assert field in events[-1]
    assert checklist.exists()


@pytest.mark.parametrize(("stage", "saved"), [("save_jobs", 0), ("label_message", 1)])
def test_diagnostics_distinguish_save_and_label_failures(tmp_path, stage, saved):
    events: list[str] = []
    service = _service_with_label_and_pages(
        [{"messages": [{"id": "private-id"}]}],
        [{
            "labelIds": [],
            "raw": _encoded_message(
                "jobalerts-noreply@linkedin.com",
                "https://www.linkedin.com/jobs/view/123",
            ),
        }],
    )
    if stage == "label_message":
        service.users.return_value.messages.return_value.modify.return_value.execute.side_effect = (
            HttpError(Mock(status=403), b"quota")
        )

    with patch(
        "roleblip.gmail.importer.append_new_jobs",
        side_effect=ChecklistStorageError("private path") if stage == "save_jobs" else None,
        return_value=1,
    ):
        with pytest.raises(GmailImportError):
            import_linkedin_alerts(service, tmp_path / "jobs.md", diagnostic=events.append)

    assert "event=failed" in events[-1]
    assert f"stage={stage}" in events[-1]
    assert f"saved={saved}" in events[-1]
    assert "labeled=0" in events[-1]
    assert "private" not in "\n".join(events)
