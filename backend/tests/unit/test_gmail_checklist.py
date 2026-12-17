from unittest.mock import patch

import pytest

from roleblip.gmail.checklist import (
    ChecklistFormatError,
    ChecklistStorageError,
    append_new_jobs,
    parse_checklist,
    update_checklist_states,
)
from roleblip.gmail.links import LinkedInJobLink

JOB_LINK_BASE_URL = "https://www.linkedin.com/comm/jobs/view"

def test_appends_new_jobs_and_preserves_existing_entries(tmp_path):
    checklist = tmp_path / "jobs.md"
    original = (
        "# Saved jobs\n\n"
        "- [x] <https://www.linkedin.com/comm/jobs/view/123?old=checked>\n"
        "- [ ] <https://www.linkedin.com/comm/jobs/view/456?old=unchecked>\n"
        "Private note\n"
    )
    checklist.write_text(original)

    added = append_new_jobs(
        checklist,
        [
            LinkedInJobLink("123", f"{JOB_LINK_BASE_URL}/123?new=ignored"),
            LinkedInJobLink("789", f"{JOB_LINK_BASE_URL}/789?trackingId=a&refId=b"),
            LinkedInJobLink("789", f"{JOB_LINK_BASE_URL}/789?duplicate=true"),
        ],
    )

    assert added == 1
    assert checklist.read_text() == (
        original
        + "- [ ] <https://www.linkedin.com/comm/jobs/view/789?trackingId=a&refId=b>\n"
    )


def test_creates_default_format_for_a_missing_checklist(tmp_path):
    checklist = tmp_path / "jobs.md"

    assert append_new_jobs(
        checklist,
        [LinkedInJobLink("123", f"{JOB_LINK_BASE_URL}/123")],
    ) == 1
    assert checklist.read_text() == "- [ ] <https://www.linkedin.com/comm/jobs/view/123>\n"


def test_rejects_malformed_checklist_without_replacing_it(tmp_path):
    checklist = tmp_path / "jobs.md"
    original = "- [ ] not-a-link\n"
    checklist.write_text(original)

    with pytest.raises(ChecklistFormatError, match="ambiguous"):
        append_new_jobs(
            checklist,
            [LinkedInJobLink("123", f"{JOB_LINK_BASE_URL}/123")],
        )

    assert checklist.read_text() == original


def test_write_failure_leaves_original_file_unchanged(tmp_path):
    checklist = tmp_path / "jobs.md"
    original = "# Saved jobs\n"
    checklist.write_text(original)

    with patch("roleblip.files.os.replace", side_effect=OSError("disk full")):
        with pytest.raises(ChecklistStorageError, match="save"):
            append_new_jobs(
                checklist,
                [LinkedInJobLink("123", f"{JOB_LINK_BASE_URL}/123")],
            )

    assert checklist.read_text() == original
    assert list(tmp_path.iterdir()) == [checklist]


def test_import_preserves_parser_states_and_deduplicates_them(tmp_path):
    checklist = tmp_path / "jobs.md"
    original = (
        "# Notes\r\n"
        "- [e] <https://www.linkedin.com/comm/jobs/view/123?old=error>\r\n"
        "- [-] <https://www.linkedin.com/comm/jobs/view/456?old=skipped>\r\n"
        "- [X] <https://www.linkedin.com/comm/jobs/view/789>\r\n"
    )
    checklist.write_bytes(original.encode())

    assert append_new_jobs(
        checklist,
        [
            LinkedInJobLink("123", f"{JOB_LINK_BASE_URL}/123"),
            LinkedInJobLink("456", f"{JOB_LINK_BASE_URL}/456"),
            LinkedInJobLink("999", f"{JOB_LINK_BASE_URL}/999"),
        ],
    ) == 1
    assert checklist.read_bytes().decode() == original + f"- [ ] <{JOB_LINK_BASE_URL}/999>\r\n"


def test_state_updates_preserve_links_notes_and_newlines():
    original = (
        "# Jobs\r\n"
        f"- [ ] <{JOB_LINK_BASE_URL}/123?tracking=a>\r\n"
        "Keep this note\n"
        f"- [ ] <{JOB_LINK_BASE_URL}/456>"
    )
    entries = parse_checklist(original)

    updated = update_checklist_states(original, {entries[0].line_index: "x", entries[1].line_index: "e"})

    assert updated == original.replace("- [ ]", "- [x]", 1).rsplit("- [ ]", 1)[0] + f"- [e] <{JOB_LINK_BASE_URL}/456>"
    assert [entry.state for entry in parse_checklist(updated)] == ["x", "e"]
