from unittest.mock import Mock

import pytest

from roleblip.files import FileStorageError
from roleblip.linkedin import job_parser
from roleblip.linkedin.models import LinkedInJobContent, ParserId, validate_job_content
from roleblip.linkedin.storage import JobStore


def test_expandable_description_parser_extracts_expanded_markup(
    expanded_description_job_html,
):
    parser = job_parser.ExpandableDescriptionJobParserV1()
    content = parser.extract("123", expanded_description_job_html)

    assert content.job_id == "123"
    assert content.title == "Python Developer"
    assert content.company == "Example"
    assert content.location == "Madrid"
    assert content.posted_time == "2 days ago"
    assert content.applicants == "10 applicants"
    assert content.criteria == {"Job preferences": "Full-time"}
    assert content.about_the_job == "Build APIs\nWith Python\n\u2022 SQL"
    assert validate_job_content(content) == "OK"


def test_top_card_parser_preserves_top_card_fields_and_formatting(job_html):
    parser = job_parser.TopCardJobParserV1()
    content = parser.extract("123", job_html)

    assert content.job_id == "123"
    assert content.title == "Python Developer"
    assert content.company == "Example"
    assert content.location == "Madrid"
    assert content.posted_time == "2 days ago"
    assert content.applicants == "10 applicants"
    assert content.criteria == {"Employment type": "Full-time"}
    assert content.about_the_job == "Build APIs\n\n\nWith Python\n\n\u2022 \nSQL"
    assert validate_job_content(content) == "OK"


def test_parser_registry_resolves_versioned_parser_ids():
    assert job_parser.PARSER_REGISTRY == {
        ParserId.EXPANDABLE_DESCRIPTION_V1: job_parser.ExpandableDescriptionJobParserV1,
        ParserId.TOP_CARD_V1: job_parser.TopCardJobParserV1,
    }


def test_parse_job_uses_expandable_parser_without_trying_top_card(
    tmp_path, monkeypatch, expanded_description_job_html,
):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    store.save_page("123", expanded_description_job_html)
    top_card_parser = Mock()
    monkeypatch.setitem(
        job_parser.PARSER_REGISTRY,
        ParserId.TOP_CARD_V1,
        lambda: top_card_parser,
    )

    outcome = job_parser.parse_job("123", store)

    assert outcome.error is None
    assert outcome.parser_id == ParserId.EXPANDABLE_DESCRIPTION_V1
    assert outcome.content is not None
    assert outcome.content.title == "Python Developer"
    top_card_parser.extract.assert_not_called()


def test_parse_job_falls_back_when_expandable_parser_raises(
    tmp_path, monkeypatch, job_html,
):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    store.save_page("123", job_html)
    expandable_parser = Mock()
    expandable_parser.extract.side_effect = ValueError("markup mismatch")
    monkeypatch.setitem(
        job_parser.PARSER_REGISTRY,
        ParserId.EXPANDABLE_DESCRIPTION_V1,
        lambda: expandable_parser,
    )

    outcome = job_parser.parse_job("123", store)

    assert outcome.error is None
    assert outcome.parser_id == ParserId.TOP_CARD_V1
    assert outcome.content is not None
    assert outcome.content.company == "Example"
    expandable_parser.extract.assert_called_once_with("123", job_html)


def test_parse_job_falls_back_after_semantic_failure_without_merging(
    tmp_path, monkeypatch, job_html,
):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    store.save_page("123", job_html)
    primary_content = LinkedInJobContent(
        job_id="123",
        title="Primary title",
        company=None,
        location="Primary location",
        about_the_job="Primary description",
    )
    primary_parser = Mock()
    primary_parser.extract.return_value = primary_content
    monkeypatch.setitem(
        job_parser.PARSER_REGISTRY,
        ParserId.EXPANDABLE_DESCRIPTION_V1,
        lambda: primary_parser,
    )
    fallback_parser = job_parser.TopCardJobParserV1()
    monkeypatch.setitem(
        job_parser.PARSER_REGISTRY,
        ParserId.TOP_CARD_V1,
        lambda: fallback_parser,
    )

    outcome = job_parser.parse_job("123", store)

    assert outcome.error is None
    assert outcome.parser_id == ParserId.TOP_CARD_V1
    assert outcome.content is not None
    assert outcome.content.title == "Python Developer"
    assert outcome.content.location == "Madrid"
    primary_parser.extract.assert_called_once_with("123", job_html)


def test_parse_job_returns_failure_when_both_parsers_fail_semantic_validation(
    tmp_path, monkeypatch, job_html,
):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    store.save_page("123", job_html)
    primary_parser = Mock()
    primary_parser.extract.return_value = LinkedInJobContent(
        job_id="123", title="Developer", company=None, about_the_job="Python"
    )
    fallback_parser = Mock()
    fallback_parser.extract.return_value = LinkedInJobContent(
        job_id="123", title=None, company="Example", about_the_job="Python"
    )
    monkeypatch.setitem(
        job_parser.PARSER_REGISTRY,
        ParserId.EXPANDABLE_DESCRIPTION_V1,
        lambda: primary_parser,
    )
    monkeypatch.setitem(
        job_parser.PARSER_REGISTRY,
        ParserId.TOP_CARD_V1,
        lambda: fallback_parser,
    )

    outcome = job_parser.parse_job("123", store)

    assert outcome.content is None
    assert outcome.parser_id is None
    assert outcome.error == "semantic_KO_missing_title"
    primary_parser.extract.assert_called_once_with("123", job_html)
    fallback_parser.extract.assert_called_once_with("123", job_html)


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
