from unittest.mock import patch

import pytest

from roleblip.gmail.checklist import (
    ChecklistFormatError,
    ChecklistStorageError,
    append_new_jobs,
)
from roleblip.gmail.links import LinkedInJobLink


def test_appends_new_jobs_and_preserves_existing_entries(tmp_path):
    checklist = tmp_path / "jobs.md"
    original = (
        "# Saved jobs\n\n"
        "- [x] <https://www.linkedin.com/jobs/view/123?old=checked>\n"
        "- [ ] <https://www.linkedin.com/jobs/view/456?old=unchecked>\n"
        "Private note\n"
    )
    checklist.write_text(original)

    added = append_new_jobs(
        checklist,
        [
            LinkedInJobLink("123", "https://www.linkedin.com/jobs/view/123?new=ignored"),
            LinkedInJobLink("789", "https://www.linkedin.com/jobs/view/789?trackingId=a&refId=b"),
            LinkedInJobLink("789", "https://www.linkedin.com/jobs/view/789?duplicate=true"),
        ],
    )

    assert added == 1
    assert checklist.read_text() == (
        original
        + "- [ ] <https://www.linkedin.com/jobs/view/789?trackingId=a&refId=b>\n"
    )


def test_creates_default_format_for_a_missing_checklist(tmp_path):
    checklist = tmp_path / "jobs.md"

    assert append_new_jobs(
        checklist,
        [LinkedInJobLink("123", "https://www.linkedin.com/jobs/view/123")],
    ) == 1
    assert checklist.read_text() == "- [ ] <https://www.linkedin.com/jobs/view/123>\n"


def test_rejects_malformed_checklist_without_replacing_it(tmp_path):
    checklist = tmp_path / "jobs.md"
    original = "- [ ] not-a-link\n"
    checklist.write_text(original)

    with pytest.raises(ChecklistFormatError, match="ambiguous"):
        append_new_jobs(
            checklist,
            [LinkedInJobLink("123", "https://www.linkedin.com/jobs/view/123")],
        )

    assert checklist.read_text() == original


def test_write_failure_leaves_original_file_unchanged(tmp_path):
    checklist = tmp_path / "jobs.md"
    original = "# Saved jobs\n"
    checklist.write_text(original)

    with patch("roleblip.gmail.checklist.os.replace", side_effect=OSError("disk full")):
        with pytest.raises(ChecklistStorageError, match="save"):
            append_new_jobs(
                checklist,
                [LinkedInJobLink("123", "https://www.linkedin.com/jobs/view/123")],
            )

    assert checklist.read_text() == original
    assert list(tmp_path.iterdir()) == [checklist]
