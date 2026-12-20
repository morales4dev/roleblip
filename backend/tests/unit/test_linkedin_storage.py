import json
from unittest.mock import patch

import pytest

from roleblip.files import FileStorageError, write_text_atomically
from roleblip.linkedin.models import (
    JobDescription,
    JobMetadata,
    LinkedInJobContent,
    ParserId,
)
from roleblip.linkedin.storage import JobStore


def record(job_id):
    return JobDescription(source_content=LinkedInJobContent(
        job_id=job_id, title="Developer", company="Example", about_the_job="Python"
    ), metadata=JobMetadata(parser=ParserId.TOP_CARD_V1))


@pytest.mark.parametrize("operation", ["write", "fsync", "replace"])
def test_atomic_write_failure_preserves_committed_file(tmp_path, operation):
    path = tmp_path / "jobs.json"
    path.write_text("original")
    target = {
        "write": "roleblip.files.os.fchmod",
        "fsync": "roleblip.files.os.fsync",
        "replace": "roleblip.files.os.replace",
    }[operation]

    with patch(target, side_effect=OSError("disk failure")):
        with pytest.raises(FileStorageError):
            write_text_atomically(path, "replacement")

    assert path.read_text() == "original"
    assert list(tmp_path.iterdir()) == [path]


def test_directory_sync_failure_keeps_complete_replacement(tmp_path):
    path = tmp_path / "jobs.json"
    path.write_text("original")

    with patch("roleblip.files.os.fsync", side_effect=[None, OSError("directory sync")]):
        with pytest.raises(FileStorageError):
            write_text_atomically(path, "complete replacement")

    assert path.read_text() == "complete replacement"


def test_output_retains_raw_previous_records_across_instances(tmp_path):
    output = tmp_path / "jobs.json"
    previous = record("1").model_dump(mode="json")
    previous.pop("metadata")
    previous["category"] = "Already enriched"
    del previous["source_content"]["location"]
    output.write_text(json.dumps([previous]))
    store = JobStore(output, tmp_path / "cache")

    store.save_record(record("2"))
    restarted = JobStore(output, tmp_path / "cache")
    restarted.save_record(record("3"))

    saved = json.loads(output.read_text())
    assert saved[0] == previous
    assert [item["source_content"]["job_id"] for item in saved] == ["1", "2", "3"]
    with pytest.raises(FileStorageError, match="already"):
        restarted.save_record(record("1"))
    assert json.loads(output.read_text()) == saved


def test_save_record_requires_parser_metadata(tmp_path):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    record_without_metadata = JobDescription(source_content=LinkedInJobContent(
        job_id="1", title="Developer", company="Example", about_the_job="Python"
    ))

    with pytest.raises(FileStorageError, match="metadata"):
        store.save_record(record_without_metadata)


@pytest.mark.parametrize("content", [
    "{broken",
    "{}",
    '[{"source_content": {"job_id": "1"}}]',
    '[{"source_content":{"job_id":"1","title":"Dev","company":"Old","company":"New","about_the_job":"Python"}}]',
])
def test_invalid_output_is_never_rebuilt(tmp_path, content):
    output = tmp_path / "jobs.json"
    output.write_text(content)

    with pytest.raises(FileStorageError):
        JobStore(output, tmp_path / "cache")

    assert output.read_text() == content


def test_duplicate_ids_are_rejected_without_choosing_a_record(tmp_path):
    output = tmp_path / "jobs.json"
    content = json.dumps([record("1").model_dump(), record("1").model_dump()])
    output.write_text(content)

    with pytest.raises(FileStorageError, match="Duplicate"):
        JobStore(output, tmp_path / "cache")

    assert output.read_text() == content


def test_cache_retains_html_and_missing_is_distinct_from_unreadable(tmp_path, job_html):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    assert store.read_page("123") is None
    store.save_page("123", job_html)
    assert store.read_page("123") == job_html

    with patch("pathlib.Path.read_text", side_effect=PermissionError("unreadable")):
        with pytest.raises(FileStorageError):
            store.read_page("123")
    with pytest.raises(FileStorageError):
        store.save_page("../unsafe", job_html)
