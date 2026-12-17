from unittest.mock import Mock

import pytest

from roleblip.files import FileStorageError
from roleblip.linkedin import job_parser
from roleblip.linkedin.models import validate_job_content
from roleblip.linkedin.storage import JobStore


def test_extraction_preserves_parser2_fields_and_formatting(job_html):
    content = job_parser.extract_job_content("123", job_html)

    assert content.job_id == "123"
    assert content.title == "Python Developer"
    assert content.company == "Example"
    assert content.location == "Madrid"
    assert content.posted_time == "2 days ago"
    assert content.applicants == "10 applicants"
    assert content.criteria == {"Employment type": "Full-time"}
    assert content.about_the_job == "Build APIs\n\n\nWith Python\n\n\u2022 \nSQL"
    assert validate_job_content(content) == "OK"


def test_unknown_markup_does_not_invent_content():
    content = job_parser.extract_job_content("123", "<div>Changed markup</div>")

    assert validate_job_content(content) == "KO"
    assert content.title is None
    assert content.about_the_job is None


def test_parse_job_reads_cached_html_without_network(
    tmp_path, monkeypatch, job_html,
):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    store.save_page("123", job_html)
    network = Mock(side_effect=AssertionError("parser must not access the network"))
    monkeypatch.setattr("requests.get", network)

    outcome = job_parser.parse_job("123", store)

    assert outcome.error is None
    assert outcome.content is not None
    assert outcome.content.job_id == "123"
    assert outcome.content.title == "Python Developer"
    network.assert_not_called()


def test_parse_job_retains_cached_markup_when_extraction_fails(tmp_path, monkeypatch):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    html = "<div>Changed markup</div>"
    store.save_page("123", html)
    network = Mock(side_effect=AssertionError("parser must not access the network"))
    monkeypatch.setattr("requests.get", network)

    outcome = job_parser.parse_job("123", store)

    assert outcome.error == "semantic_KO_missing_title,company,about_the_job"
    assert outcome.content is None
    assert store.read_page("123") == html
    network.assert_not_called()


def test_parse_job_fails_explicitly_when_the_cache_page_is_missing(tmp_path):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")

    with pytest.raises(FileStorageError, match="missing"):
        job_parser.parse_job("123", store)
