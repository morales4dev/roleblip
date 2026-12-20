import json
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from roleblip.files import FileStorageError
from roleblip.gmail.checklist import ChecklistStorageError
from roleblip.linkedin import batch_processor, job_parser, page_fetcher
from roleblip.linkedin.batch_processor import (
    ParseInputError,
    ParseOptions,
    _prepare_run,
    parse_jobs,
)
from roleblip.linkedin.settings import ParserSettings
from roleblip.linkedin.storage import JobStore
from roleblip.util.capture_page import PageCaptureOutcome


def checklist_line(job_id, state=" "):
    return f"- [{state}] <https://www.linkedin.com/comm/jobs/view/{job_id}>\n"


def saved_record(job_id):
    return {"source_content": {
        "job_id": job_id, "title": "Developer", "company": "Example",
        "about_the_job": "Python",
    }}


def capture_outcome(url, *, html=None, status_code=200, headers=None, error=None):
    return PageCaptureOutcome(
        url=url,
        html=html,
        status_code=status_code,
        final_url=url,
        headers=headers or {},
        error=error,
    )


def test_parse_options_centralize_default_throughput_and_pacing(tmp_path):
    options = ParseOptions(
        input_path=tmp_path / "jobs.md",
        output_path=tmp_path / "jobs.json",
    )

    assert options.settings.batch_size == 10
    assert options.settings.max_jobs_per_run == 100
    assert (
        options.settings.url_delay_min_seconds,
        options.settings.url_delay_max_seconds,
    ) == (60, 240)
    assert (
        options.settings.batch_delay_min_seconds,
        options.settings.batch_delay_max_seconds,
    ) == (300, 2700)
    assert (
        options.settings.rate_limit_delay_min_seconds,
        options.settings.rate_limit_delay_max_seconds,
    ) == (900, 1800)


@pytest.mark.parametrize(
    "overrides",
    [
        {"batch_size": 0},
        {"batch_size": 11},
        {"max_jobs_per_run": 0},
        {"url_delay_min_seconds": -1},
        {"url_delay_min_seconds": 241},
        {"batch_delay_min_seconds": 2701},
        {"rate_limit_delay_min_seconds": 0},
        {"rate_limit_delay_min_seconds": 1801},
    ],
)
def test_parse_options_reject_invalid_throughput_or_delay_settings(tmp_path, overrides):
    with pytest.raises(ValidationError):
        ParserSettings(**overrides)


def test_prepare_reconciles_saved_success_and_selects_only_pending(tmp_path):
    checklist = tmp_path / "jobs.md"
    output = tmp_path / "jobs.json"
    checklist.write_text(
        checklist_line("1") + checklist_line("2", "e") + checklist_line("3")
        + checklist_line("4", "-") + checklist_line("5")
    )
    output.write_text(json.dumps([saved_record("1")]))
    store = JobStore(output, tmp_path / "cache")

    state = _prepare_run(checklist, store)

    assert state.reconciled == 1
    assert [entry.job_link.job_id for entry in state.pending] == ["5", "3"]
    assert checklist.read_text().startswith(checklist_line("1", "x"))
    assert json.loads(output.read_text()) == [saved_record("1")]


def test_missing_completed_output_fails_without_resetting_state(tmp_path):
    checklist = tmp_path / "jobs.md"
    original = checklist_line("1", "x")
    checklist.write_text(original)
    store = JobStore(tmp_path / "jobs.json", tmp_path / "cache")

    with pytest.raises(FileStorageError, match="Completed"):
        _prepare_run(checklist, store)
    assert checklist.read_text() == original


@pytest.mark.parametrize("alias", ["same_output", "hardlink", "cache_page"])
def test_preflight_rejects_persistent_path_aliases(tmp_path, alias):
    checklist = tmp_path / "jobs.md"
    checklist.write_text(checklist_line("123"))
    output = tmp_path / "jobs.json"
    cache = tmp_path / "cache"
    if alias == "same_output":
        output = checklist
    elif alias == "hardlink":
        output.hardlink_to(checklist)
    else:
        cache.mkdir()
        (cache / "123.html").hardlink_to(checklist)

    if alias in {"same_output", "hardlink"}:
        with pytest.raises(FileStorageError):
            JobStore(output, cache)
    else:
        store = JobStore(output, cache)
        with pytest.raises(ParseInputError, match="alias"):
            _prepare_run(checklist, store)
    assert checklist.read_text() == checklist_line("123")


@pytest.mark.parametrize("count,batch_size", [(13, 10), (125, 10), (13, 3)])
def test_bounded_runs_count_errors_preserve_order_and_apply_exact_pacing(
    tmp_path, monkeypatch, response_factory, count, batch_size,
):
    checklist = tmp_path / "jobs.md"
    output = tmp_path / "jobs.json"
    checklist.write_text("".join(checklist_line(str(i)) for i in range(1, count + 1)))
    calls, sleeps = [], []

    def fetch(urls):
        for url in urls:
            job_id = url.rsplit("/", 1)[1]
            calls.append(job_id)
            html = (
                "<div>Changed markup</div>"
                if int(job_id) % 5 == 0
                else response_factory(url=url).text
            )
            yield capture_outcome(url, html=html)

    monkeypatch.setattr(page_fetcher, "capture_pages", fetch)
    monkeypatch.setattr(page_fetcher.random, "uniform", lambda low, high: low)
    monkeypatch.setattr(page_fetcher.time, "sleep", sleeps.append)

    result = parse_jobs(
        checklist,
        output,
        settings=ParserSettings(batch_size=batch_size),
        cache_dir=tmp_path / "cache",
    )

    attempted = min(count, 100)
    ids = list(range(count, count - attempted, -1))
    assert calls == [str(i) for i in ids]
    assert result.attempted == attempted
    assert result.failed == sum(i % 5 == 0 for i in ids)
    assert result.saved == attempted - result.failed
    assert result.skipped == count - attempted
    batches = (attempted + batch_size - 1) // batch_size
    assert sleeps.count(60) == attempted - batches
    assert sleeps.count(300) == batches - 1
    saved = json.loads(output.read_text())
    assert [item["source_content"]["job_id"] for item in saved] == [
        str(i) for i in ids if i % 5 != 0
    ]
    assert all(
        item["metadata"]["parser"] == "TopCardJobParserV1"
        for item in saved
    )
    entries = batch_processor.parse_checklist(checklist.read_text())
    assert sum(entry.state == "-" for entry in entries) == count - attempted
    assert sum(entry.state == "e" for entry in entries) == result.failed
    assert all(entry.state != " " for entry in entries)


def test_configured_job_limit_marks_unattempted_pending_jobs_skipped(
    tmp_path, monkeypatch, response_factory,
):
    checklist = tmp_path / "jobs.md"
    output = tmp_path / "jobs.json"
    checklist.write_text(
        checklist_line("1") + checklist_line("2") + checklist_line("3")
    )
    fetched = []

    def fetch(urls):
        for url in urls:
            fetched.append(url)
            yield capture_outcome(url, html=response_factory(url=url).text)

    monkeypatch.setattr(page_fetcher, "capture_pages", fetch)
    monkeypatch.setattr(page_fetcher.time, "sleep", lambda _: None)

    result = parse_jobs(
        checklist,
        output,
        settings=ParserSettings(max_jobs_per_run=2),
        cache_dir=tmp_path / "cache",
    )

    assert [url.rsplit("/", 1)[1] for url in fetched] == ["3", "2"]
    assert result.attempted == 2
    assert result.skipped == 1
    entries = batch_processor.parse_checklist(checklist.read_text())
    assert [entry.state for entry in entries] == ["-", "x", "x"]


def test_parser_starts_only_after_capture_iterator_closes(
    tmp_path, monkeypatch, job_html,
):
    checklist = tmp_path / "jobs.md"
    output = tmp_path / "jobs.json"
    checklist.write_text(checklist_line("1") + checklist_line("2"))
    capture_closed = []
    original_parse = job_parser.parse_job

    def captures(urls):
        try:
            for url in urls:
                yield PageCaptureOutcome(
                    url=url, html=job_html, status_code=200, final_url=url
                )
        finally:
            capture_closed.append(True)

    def parse(job_id, store, **kwargs):
        assert capture_closed == [True]
        return original_parse(job_id, store, **kwargs)

    monkeypatch.setattr(page_fetcher, "capture_pages", captures)
    monkeypatch.setattr(page_fetcher.time, "sleep", lambda _: None)
    monkeypatch.setattr(job_parser, "parse_job", parse)

    result = parse_jobs(checklist, output, cache_dir=tmp_path / "cache")

    assert result.attempted == 2
    assert result.saved == 2


def test_mismatched_fetcher_job_ids_abort_before_parsing_or_checklist_updates(
    tmp_path, monkeypatch,
):
    checklist = tmp_path / "jobs.md"
    output = tmp_path / "jobs.json"
    original_checklist = checklist_line("123")
    checklist.write_text(original_checklist)
    output.write_text("[]\n")
    parse = Mock(side_effect=AssertionError("mismatched outcomes must not be parsed"))
    monkeypatch.setattr(job_parser, "parse_job", parse)
    monkeypatch.setattr(
        page_fetcher.LinkedInPageFetcher,
        "fetch",
        lambda self, _links: [page_fetcher.PageReady(job_id="456", source="network")],
    )

    with pytest.raises(RuntimeError, match="identity and order"):
        parse_jobs(checklist, output, cache_dir=tmp_path / "cache")

    assert checklist.read_text() == original_checklist
    assert output.read_text() == "[]\n"
    parse.assert_not_called()


def test_two_batches_and_next_run_preserve_records_and_reconcile_without_fetching(
    tmp_path, monkeypatch, response_factory,
):
    checklist = tmp_path / "jobs.md"
    output = tmp_path / "jobs.json"
    previous = saved_record("0")
    previous["category"] = "Existing enrichment"
    output.write_text(json.dumps([previous]))
    checklist.write_text("".join(checklist_line(str(i)) for i in range(14)))
    calls = []

    def fetch(urls):
        for url in urls:
            calls.append(url.rsplit("/", 1)[1])
            yield capture_outcome(url, html=response_factory(url=url).text)

    monkeypatch.setattr(page_fetcher, "capture_pages", fetch)
    monkeypatch.setattr(page_fetcher.random, "uniform", lambda low, high: low)
    monkeypatch.setattr(page_fetcher.time, "sleep", lambda delay: None)

    first = parse_jobs(checklist, output, cache_dir=tmp_path / "cache")
    first_records = json.loads(output.read_text())
    checklist.write_text(checklist.read_text() + checklist_line("14"))
    second = parse_jobs(checklist, output, cache_dir=tmp_path / "cache")

    assert (first.attempted, first.reconciled) == (13, 1)
    assert second.attempted == 1
    assert calls == [str(i) for i in range(13, 0, -1)] + ["14"]
    assert json.loads(output.read_text())[:-1] == first_records
    assert first_records[0] == previous


def test_terminal_states_are_not_retried_even_with_cache(tmp_path, monkeypatch, job_html):
    checklist = tmp_path / "jobs.md"
    output = tmp_path / "jobs.json"
    output.write_text(json.dumps([saved_record("1")]))
    checklist.write_text(
        checklist_line("1", "X") + checklist_line("2", "e")
        + checklist_line("3", "-") + checklist_line("4")
    )
    cache = tmp_path / "cache"
    cache.mkdir()
    for job_id in ("2", "3", "4"):
        (cache / f"{job_id}.html").write_text(job_html)
    fetch = Mock(side_effect=AssertionError("cached pages must not be captured"))
    monkeypatch.setattr(page_fetcher, "capture_pages", fetch)

    result = parse_jobs(checklist, output, cache_dir=cache)

    assert (result.attempted, result.saved) == (1, 1)
    assert checklist_line("2", "e") in checklist.read_text()
    assert checklist_line("3", "-") in checklist.read_text()
    fetch.assert_not_called()


def test_restart_after_json_commit_neither_fetches_nor_extracts_saved_job(
    tmp_path, monkeypatch, response_factory,
):
    checklist = tmp_path / "jobs.md"
    output = tmp_path / "jobs.json"
    checklist.write_text(checklist_line("1") + checklist_line("2"))
    calls = []

    def fetch(urls):
        for url in urls:
            calls.append(url)
            yield capture_outcome(url, html=response_factory(url=url).text)

    monkeypatch.setattr(page_fetcher, "capture_pages", fetch)
    original_write = batch_processor.write_checklist
    monkeypatch.setattr(
        batch_processor, "write_checklist", Mock(side_effect=FileStorageError("checklist failure"))
    )

    with pytest.raises(FileStorageError):
        parse_jobs(checklist, output, cache_dir=tmp_path / "cache")
    assert calls == [
        "https://www.linkedin.com/comm/jobs/view/2",
        "https://www.linkedin.com/comm/jobs/view/1",
    ]
    assert json.loads(output.read_text())[0]["source_content"]["job_id"] == "2"
    assert checklist.read_text() == checklist_line("1") + checklist_line("2")

    monkeypatch.setattr(batch_processor, "write_checklist", original_write)
    checklist.write_text(checklist_line("1", "-") + checklist_line("2"))
    forbidden = Mock(side_effect=AssertionError("saved job must be reused"))
    monkeypatch.setattr(page_fetcher, "capture_pages", forbidden)
    monkeypatch.setattr(job_parser, "extract_job_content", forbidden)
    result = parse_jobs(checklist, output, cache_dir=tmp_path / "cache")

    assert (result.attempted, result.reconciled) == (0, 1)
    assert checklist.read_text() == checklist_line("1", "-") + checklist_line("2", "x")
    forbidden.assert_not_called()


def test_storage_failure_leaves_unattempted_jobs_pending(tmp_path, monkeypatch, response_factory):
    checklist = tmp_path / "jobs.md"
    original = "".join(checklist_line(str(i)) for i in range(125))
    checklist.write_text(original)
    calls = []

    def fetch(urls):
        for url in urls:
            calls.append(url)
            yield capture_outcome(url, html="<html></html>")

    monkeypatch.setattr(page_fetcher, "capture_pages", fetch)
    monkeypatch.setattr(JobStore, "save_page", Mock(side_effect=FileStorageError("disk full")))

    with pytest.raises(FileStorageError):
        parse_jobs(checklist, tmp_path / "jobs.json", cache_dir=tmp_path / "cache")
    assert checklist.read_text() == original
    assert len(calls) == 1


@pytest.mark.parametrize("size", [0, -1, 11, "10", True])
def test_invalid_batch_configuration_precedes_io(tmp_path, size):
    with pytest.raises(ValidationError):
        ParserSettings(batch_size=size)
    assert list(tmp_path.iterdir()) == []


def test_two_batch_failure_recovery_harness(tmp_path, monkeypatch, response_factory, job_html):
    checklist = tmp_path / "jobs.md"
    output = tmp_path / "jobs.json"
    previous = saved_record("0")
    previous["category"] = "Existing"
    output.write_text(json.dumps([previous]))
    checklist.write_text("".join(checklist_line(str(i)) for i in range(13)))
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "11.html").write_text(job_html)
    calls, sleeps = [], []
    original_write = batch_processor.write_checklist

    def fetch(urls):
        for url in urls:
            job_id = url.rsplit("/", 1)[1]
            calls.append(job_id)
            if job_id == "9":
                yield capture_outcome(
                    url, status_code=429, headers={"retry-after": "900"}, error="http_status"
                )
            else:
                html = (
                    "<div>changed markup</div>"
                    if job_id == "10"
                    else response_factory(url=url).text
                )
                yield capture_outcome(url, html=html)

    def sleep(delay):
        if delay == 900:
            assert checklist_line("9") in checklist.read_text()
        sleeps.append(delay)

    def interrupt_last_mark(path, content):
        if checklist_line("1", "x") in content:
            raise ChecklistStorageError("simulated interruption after JSON commit")
        original_write(path, content)

    monkeypatch.setattr(page_fetcher, "capture_pages", fetch)
    monkeypatch.setattr(page_fetcher.random, "uniform", lambda low, high: low)
    monkeypatch.setattr(page_fetcher.time, "sleep", sleep)
    monkeypatch.setattr(batch_processor, "write_checklist", interrupt_last_mark)
    with pytest.raises(ChecklistStorageError):
        parse_jobs(checklist, output, cache_dir=cache)

    records = json.loads(output.read_text())
    assert records[0] == previous
    assert len(records) == 11
    assert records[-1]["source_content"]["job_id"] == "1"
    assert checklist_line("1") in checklist.read_text()
    assert checklist_line("9", "e") in checklist.read_text()
    assert checklist_line("10", "e") in checklist.read_text()
    assert (cache / "10.html").read_text() == "<div>changed markup</div>"
    assert not (cache / "9.html").exists()
    assert calls == ["12", "10", "9", "8", "7", "6", "5", "4", "3", "2", "1"]
    assert sleeps.count(60) == 9
    assert sleeps.count(300) == 1
    assert sleeps.count(900) == 1

    forbidden = Mock(side_effect=AssertionError("restart must only reconcile"))
    monkeypatch.setattr(batch_processor, "write_checklist", original_write)
    monkeypatch.setattr(page_fetcher, "capture_pages", forbidden)
    monkeypatch.setattr(job_parser, "extract_job_content", forbidden)
    monkeypatch.setattr("time.sleep", forbidden)
    recovered = parse_jobs(checklist, output, cache_dir=cache)

    assert (recovered.attempted, recovered.reconciled) == (0, 1)
    assert json.loads(output.read_text()) == records
    assert checklist_line("1", "x") in checklist.read_text()
    forbidden.assert_not_called()
