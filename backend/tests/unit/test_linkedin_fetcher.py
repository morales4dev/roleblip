from unittest.mock import Mock

import pytest

from roleblip.files import FileStorageError
from roleblip.gmail.links import LinkedInJobLink
from roleblip.linkedin import page_fetcher
from roleblip.linkedin.settings import ParserSettings
from roleblip.linkedin.storage import JobStore
from roleblip.util.capture_page import PageCaptureOutcome


def job_link(job_id):
    return LinkedInJobLink(
        job_id=job_id,
        url=f"https://www.linkedin.com/comm/jobs/view/{job_id}",
    )


def fetch_pages(links, store, **kwargs):
    fetcher = page_fetcher.LinkedInPageFetcher(
        store,
        settings=ParserSettings(**kwargs),
    )
    return fetcher.fetch(links)


def test_cached_pages_are_returned_without_starting_playwright(tmp_path, monkeypatch):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    store.save_page("123", "<html>cached</html>")
    capture = Mock(side_effect=AssertionError("cache hits must not launch Playwright"))
    monkeypatch.setattr(page_fetcher, "capture_pages", capture)

    outcomes = fetch_pages([job_link("123")], store)

    assert len(outcomes) == 1
    assert isinstance(outcomes[0], page_fetcher.PageReady)
    assert outcomes[0].job_id == "123"
    assert outcomes[0].source == "cache"
    capture.assert_not_called()


def test_cache_only_batches_do_not_sleep(tmp_path, monkeypatch):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    links = [job_link(str(job_id)) for job_id in range(11)]
    for link in links:
        store.save_page(link.job_id, "<html>cached</html>")
    sleeps = []
    capture = Mock(side_effect=AssertionError("cache hits must not be captured"))
    monkeypatch.setattr(page_fetcher, "capture_pages", capture)
    monkeypatch.setattr(page_fetcher.time, "sleep", sleeps.append)

    outcomes = fetch_pages(links, store)

    assert len(outcomes) == len(links)
    assert sleeps == []
    capture.assert_not_called()


def test_mixed_cache_and_network_work_only_paces_active_batches(tmp_path, monkeypatch):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    links = [job_link(str(job_id)) for job_id in range(1, 16)]
    for job_id in (1, 2, 3, 5, 7, 8, 9, 10, 15):
        store.save_page(str(job_id), "<html>cached</html>")
    cached_ids = {"1", "2", "3", "5", "7", "8", "9", "10", "15"}
    network_links = [link for link in links if link.job_id not in cached_ids]
    captured_urls = []
    sleeps = []

    def captures(urls):
        assert urls == [link.url for link in network_links]
        for url in urls:
            captured_urls.append(url)
            yield PageCaptureOutcome(
                url=url,
                html="<html>ready</html>",
                status_code=200,
                final_url=url,
            )

    monkeypatch.setattr(page_fetcher, "capture_pages", captures)
    monkeypatch.setattr(page_fetcher.random, "uniform", lambda low, high: low)
    monkeypatch.setattr(page_fetcher.time, "sleep", sleeps.append)

    outcomes = fetch_pages(
        links,
        store,
        batch_size=3,
        url_delay_min_seconds=11,
        url_delay_max_seconds=22,
        batch_delay_min_seconds=33,
        batch_delay_max_seconds=44,
    )

    assert [outcome.job_id for outcome in outcomes] == [
        link.job_id for link in links
    ]
    assert captured_urls == [link.url for link in network_links]
    assert sleeps == [11, 33, 11, 33, 11]


def test_successful_pages_are_cached_before_capture_iterator_advances(tmp_path, monkeypatch):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    links = [job_link("2"), job_link("1")]
    html_by_url = {link.url: f"<html>{link.job_id}</html>" for link in links}

    def captures(urls):
        assert urls == [link.url for link in links]
        for index, url in enumerate(urls):
            if index:
                previous_id = links[index - 1].job_id
                assert store.read_page(previous_id) == html_by_url[links[index - 1].url]
            yield PageCaptureOutcome(
                url=url,
                html=html_by_url[url],
                status_code=200,
                final_url=url,
            )

    monkeypatch.setattr(page_fetcher, "capture_pages", captures)
    monkeypatch.setattr(page_fetcher.time, "sleep", lambda _: None)

    outcomes = fetch_pages(links, store)

    assert [outcome.job_id for outcome in outcomes] == ["2", "1"]
    assert all(isinstance(outcome, page_fetcher.PageReady) for outcome in outcomes)
    assert [outcome.source for outcome in outcomes] == ["network", "network"]
    assert [store.read_page(job_id) for job_id in ("2", "1")] == [
        html_by_url[links[0].url],
        html_by_url[links[1].url],
    ]


def test_capture_failure_is_per_job_and_later_urls_are_processed(tmp_path, monkeypatch):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    links = [job_link("2"), job_link("1")]

    def captures(urls):
        yield PageCaptureOutcome(
            url=urls[0], status_code=200, final_url=urls[0], error="playwright_timeout"
        )
        yield PageCaptureOutcome(
            url=urls[1], html="<html>ready</html>", status_code=200, final_url=urls[1]
        )

    monkeypatch.setattr(page_fetcher, "capture_pages", captures)
    monkeypatch.setattr(page_fetcher.time, "sleep", lambda _: None)

    outcomes = fetch_pages(links, store)

    assert [outcome.job_id for outcome in outcomes] == ["2", "1"]
    assert isinstance(outcomes[0], page_fetcher.PageFetchFailure)
    assert outcomes[0].reason == "capture_playwright_timeout"
    assert isinstance(outcomes[1], page_fetcher.PageReady)
    assert store.read_page("2") is None
    assert store.read_page("1") == "<html>ready</html>"


def test_redirect_to_different_job_is_not_cached(tmp_path, monkeypatch):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    link = job_link("123")

    def captures(urls):
        yield PageCaptureOutcome(
            url=urls[0],
            html="<html>wrong job</html>",
            status_code=200,
            final_url="https://www.linkedin.com/jobs/view/456/",
        )

    monkeypatch.setattr(page_fetcher, "capture_pages", captures)

    outcomes = fetch_pages([link], store)

    assert isinstance(outcomes[0], page_fetcher.PageFetchFailure)
    assert outcomes[0].reason == "job_id_mismatch"
    assert store.read_page("123") is None


def test_redirect_to_same_job_with_normalized_path_is_cached(tmp_path, monkeypatch):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    link = job_link("123")

    def captures(urls):
        yield PageCaptureOutcome(
            url=urls[0],
            html="<html>right job</html>",
            status_code=200,
            final_url="https://www.linkedin.com/jobs/view/123/",
        )

    monkeypatch.setattr(page_fetcher, "capture_pages", captures)

    outcomes = fetch_pages([link], store)

    assert isinstance(outcomes[0], page_fetcher.PageReady)
    assert outcomes[0].source == "network"
    assert store.read_page("123") == "<html>right job</html>"


def test_rate_limit_cooldown_is_honored_and_outcome_returns_after_capture(
    tmp_path, monkeypatch,
):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    links = [job_link("2"), job_link("1")]
    sleeps = []

    def captures(urls):
        yield PageCaptureOutcome(
            url=urls[0],
            status_code=429,
            final_url=urls[0],
            headers={"retry-after": "1200"},
            error="http_status",
        )
        yield PageCaptureOutcome(
            url=urls[1],
            html="<html>ready</html>",
            status_code=200,
            final_url=urls[1],
        )

    monkeypatch.setattr(page_fetcher, "capture_pages", captures)
    monkeypatch.setattr(page_fetcher.random, "uniform", lambda low, high: low)
    monkeypatch.setattr(page_fetcher.time, "sleep", sleeps.append)

    outcomes = fetch_pages(links, store)

    assert [outcome.job_id for outcome in outcomes] == ["2", "1"]
    assert isinstance(outcomes[0], page_fetcher.PageRateLimited)
    assert outcomes[0].retry_after_seconds == 1200
    assert isinstance(outcomes[1], page_fetcher.PageReady)
    assert sleeps == [1200, 60]
    assert store.read_page("2") is None
    assert store.read_page("1") == "<html>ready</html>"


def test_configured_rate_limit_cooldown_and_retry_after_are_additive(
    tmp_path, monkeypatch,
):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    links = [job_link("2"), job_link("1")]
    sleeps = []

    def captures(urls):
        yield PageCaptureOutcome(
            url=urls[0], status_code=429, final_url=urls[0], error="http_status"
        )
        yield PageCaptureOutcome(
            url=urls[1],
            html="<html>ready</html>",
            status_code=200,
            final_url=urls[1],
        )

    monkeypatch.setattr(page_fetcher, "capture_pages", captures)
    monkeypatch.setattr(page_fetcher.random, "uniform", lambda low, high: low)
    monkeypatch.setattr(page_fetcher.time, "sleep", sleeps.append)

    outcomes = fetch_pages(
        links,
        store,
        rate_limit_delay_min_seconds=1200,
        rate_limit_delay_max_seconds=1300,
        url_delay_min_seconds=5,
        url_delay_max_seconds=6,
    )

    assert isinstance(outcomes[0], page_fetcher.PageRateLimited)
    assert isinstance(outcomes[1], page_fetcher.PageReady)
    assert sleeps == [1200, 5]


def test_cache_write_failure_stops_fetching_and_raises(tmp_path, monkeypatch):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    links = [job_link("2"), job_link("1")]
    advanced = []

    def captures(urls):
        for url in urls:
            advanced.append(url)
            yield PageCaptureOutcome(
                url=url, html="<html>ready</html>", status_code=200, final_url=url
            )

    monkeypatch.setattr(page_fetcher, "capture_pages", captures)
    monkeypatch.setattr(store, "save_page", Mock(side_effect=FileStorageError("disk failure")))

    with pytest.raises(FileStorageError):
        fetch_pages(links, store)

    assert advanced == [links[0].url]


def test_fetcher_accepts_more_jobs_than_the_default_run_limit(tmp_path, monkeypatch):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    links = [job_link(str(job_id)) for job_id in range(101)]
    for link in links:
        store.save_page(link.job_id, "<html>cached</html>")
    monkeypatch.setattr(page_fetcher.time, "sleep", lambda _: None)

    outcomes = fetch_pages(links, store)

    assert len(outcomes) == 101
    assert all(
        isinstance(outcome, page_fetcher.PageReady)
        and outcome.source == "cache"
        for outcome in outcomes
    )


@pytest.mark.parametrize("batch_size", [0, -1, 11])
def test_invalid_batch_size_fails_before_cache_or_browser_io(tmp_path, monkeypatch, batch_size):
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")
    read = Mock(side_effect=AssertionError("invalid batch size must fail before I/O"))
    capture = Mock(side_effect=AssertionError("invalid batch size must fail before I/O"))
    monkeypatch.setattr(store, "read_page", read)
    monkeypatch.setattr(page_fetcher, "capture_pages", capture)

    with pytest.raises(ValueError, match="batch"):
        fetch_pages([job_link("123")], store, batch_size=batch_size)

    read.assert_not_called()
    capture.assert_not_called()
