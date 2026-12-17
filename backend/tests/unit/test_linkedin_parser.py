import importlib
from unittest.mock import Mock

import pytest

from roleblip.files import FileStorageError
from roleblip.linkedin import job_parser
from roleblip.linkedin.models import JobDescription, validate_job_content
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


def test_production_parser_import_has_no_network_or_sleep(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("import must not perform I/O or wait")

    monkeypatch.setattr("requests.get", forbidden)
    monkeypatch.setattr("time.sleep", forbidden)
    importlib.reload(job_parser)


def test_url_list_preserves_order_caches_before_extraction_and_yields_incrementally(
    tmp_path, monkeypatch, response_factory,
):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    calls, sleeps = [], []
    original_extract = job_parser.extract_job_content

    def fetch(url, **kwargs):
        assert kwargs["timeout"] == 15
        calls.append(url.rsplit("/", 1)[1])
        if len(calls) == 2:
            assert "2" in store.saved_ids
        return response_factory(url=url)

    def extract(job_id, html):
        assert store.read_page(job_id) == html
        return original_extract(job_id, html)

    monkeypatch.setattr(job_parser.requests, "get", fetch)
    monkeypatch.setattr(job_parser, "extract_job_content", extract)
    monkeypatch.setattr(job_parser.random, "uniform", lambda low, high: low)
    monkeypatch.setattr(job_parser.time, "sleep", sleeps.append)
    urls = [f"https://www.linkedin.com/comm/jobs/view/{job_id}" for job_id in ["2", "1"]]
    outcomes = job_parser.parse_job_batch(urls, store)

    first = next(outcomes)
    assert calls == ["2"]
    assert sleeps == []
    assert first.content is not None
    store.save_record(JobDescription(source_content=first.content))
    second = next(outcomes)
    assert second.job_id == "1"
    assert list(outcomes) == []
    assert calls == ["2", "1"]
    assert sleeps == [60]


def test_cached_failed_content_is_retained_without_network(tmp_path, monkeypatch):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    html = "<div>Markup changed</div>"
    store.save_page("123", html)
    fetch = Mock(side_effect=AssertionError("cached page must not be fetched"))
    monkeypatch.setattr(job_parser.requests, "get", fetch)

    outcome, = job_parser.parse_job_batch(["https://www.linkedin.com/comm/jobs/view/123"], store)

    assert outcome.error is not None
    assert outcome.content is None
    assert store.read_page("123") == html
    fetch.assert_not_called()


def test_interruption_after_cache_commit_recovers_success_locally(
    tmp_path, monkeypatch, job_html,
):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    store.save_page("123", job_html)
    fetch = Mock(side_effect=AssertionError("must recover locally"))
    monkeypatch.setattr(job_parser.requests, "get", fetch)
    restarted = JobStore(store.output_path, store.cache_dir)

    outcome, = job_parser.parse_job_batch(["https://www.linkedin.com/comm/jobs/view/123"], restarted)

    assert outcome.error is None
    assert outcome.content.title == "Python Developer"
    assert restarted.read_page("123") == job_html
    fetch.assert_not_called()


def test_empty_batch_has_no_requests_or_waits(tmp_path, monkeypatch):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    forbidden = Mock(side_effect=AssertionError("empty batch must be idle"))
    monkeypatch.setattr(job_parser.requests, "get", forbidden)
    monkeypatch.setattr(job_parser.time, "sleep", forbidden)

    assert list(job_parser.parse_job_batch([], store)) == []
    forbidden.assert_not_called()


def test_cache_write_failure_stops_before_extraction(tmp_path, monkeypatch, response_factory):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    monkeypatch.setattr(job_parser.requests, "get", lambda *args, **kwargs: response_factory())
    monkeypatch.setattr(store, "save_page", Mock(side_effect=FileStorageError("disk failure")))
    extract = Mock(side_effect=AssertionError("must save before extracting"))
    monkeypatch.setattr(job_parser, "extract_job_content", extract)

    with pytest.raises(FileStorageError):
        list(job_parser.parse_job_batch(["https://www.linkedin.com/comm/jobs/view/123"], store))
    extract.assert_not_called()


@pytest.mark.parametrize("header,expected", [
    (None, 900), ("2400", 2400), ("600", 900),
    ("Thu, 01 Jan 1970 00:40:00 GMT", 2400), ("invalid", 900),
])
def test_429_has_random_minimum_respects_server_deadline_and_never_caches(
    tmp_path, monkeypatch, response_factory, header, expected,
):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    fetch = Mock(return_value=response_factory(
        429, headers={} if header is None else {"Retry-After": header},
    ))
    sleeps, events = [], []
    monkeypatch.setattr(job_parser.requests, "get", fetch)
    monkeypatch.setattr(job_parser.time, "time", lambda: 0)
    monkeypatch.setattr(job_parser.time, "sleep", sleeps.append)
    monkeypatch.setattr(job_parser.random, "uniform", lambda low, high: low)
    outcomes = job_parser.parse_job_batch(
        ["https://www.linkedin.com/comm/jobs/view/123"], store, diagnostic=events.append
    )

    outcome = next(outcomes)
    assert sleeps == []
    assert outcome.error is not None
    assert outcome.rate_limited
    assert list(outcomes) == []
    assert sleeps == [expected]
    assert store.read_page("123") is None
    assert fetch.call_count == 1
    if header == "invalid":
        assert any("retry_after_invalid" in event for event in events)


@pytest.mark.parametrize("status,url,html", [
    (404, None, None),
    (200, "https://www.linkedin.com/login", None),
    (200, None, '<form><input type="password"></form>'),
])
def test_known_error_responses_are_not_accepted_or_cached(
    tmp_path, monkeypatch, response_factory, status, url, html,
):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    monkeypatch.setattr(
        job_parser.requests, "get",
        lambda *args, **kwargs: response_factory(status, html=html, url=url),
    )

    outcome, = job_parser.parse_job_batch(["https://www.linkedin.com/comm/jobs/view/123"], store)

    assert outcome.error is not None
    assert store.read_page("123") is None
