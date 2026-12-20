import base64
import json
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import Mock

import pytest
from googleapiclient.errors import HttpError

from roleblip.cli import InputError, load_comparison_inputs, main


@pytest.mark.parametrize("valid", [True, False])
def test_parse_command_persists_validated_results_and_reports_failures(
    tmp_path, monkeypatch, response_factory, capsys, valid,
):
    from roleblip.linkedin import page_fetcher
    from roleblip.util.capture_page import PageCaptureOutcome

    checklist = tmp_path / "jobs.md"
    output = tmp_path / "jobs.json"
    checklist.write_text("- [ ] <https://www.linkedin.com/comm/jobs/view/123?private=tracking>\n")

    def capture(urls):
        for url in urls:
            html = response_factory(url=url).text if valid else "<div>changed</div>"
            yield PageCaptureOutcome(
                url=url, html=html, status_code=200, final_url=url
            )

    monkeypatch.setattr(page_fetcher, "capture_pages", capture)

    exit_code = main([
        "parse-jobs", "--input", str(checklist), "--output", str(output),
        "--cache-dir", str(tmp_path / "cache"), "--batch-size", "1",
    ])

    captured = capsys.readouterr()
    assert exit_code == (0 if valid else 1)
    assert ("- [x]" if valid else "- [e]") in checklist.read_text()
    assert len(json.loads(output.read_text())) == (1 if valid else 0)
    assert "event=run_complete" in captured.err
    assert "private=tracking" not in captured.err
    assert str(output) in captured.out


@pytest.mark.parametrize("size", ["0", "11"])
def test_parse_command_rejects_configuration_before_io(tmp_path, size, capsys):
    exit_code = main([
        "parse-jobs", "--input", str(tmp_path / "missing.md"),
        "--output", str(tmp_path / "jobs.json"), "--batch-size", size,
    ])

    assert exit_code == 2
    assert "event=run_failed" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_parse_command_applies_overrides_and_job_limit(
    tmp_path, monkeypatch, response_factory, capsys,
):
    from roleblip.linkedin import page_fetcher
    from roleblip.util.capture_page import PageCaptureOutcome

    checklist = tmp_path / "jobs.md"
    output = tmp_path / "jobs.json"
    checklist.write_text(
        "- [ ] <https://www.linkedin.com/comm/jobs/view/1>\n"
        "- [ ] <https://www.linkedin.com/comm/jobs/view/2>\n"
    )
    fetched = []

    def capture(urls):
        for url in urls:
            fetched.append(url)
            yield PageCaptureOutcome(
                url=url,
                html=response_factory(url=url).text,
                status_code=200,
                final_url=url,
            )

    monkeypatch.setattr(page_fetcher, "capture_pages", capture)
    monkeypatch.setattr(page_fetcher.time, "sleep", lambda _: None)

    exit_code = main([
        "parse-jobs", "--input", str(checklist), "--output", str(output),
        "--cache-dir", str(tmp_path / "cache"), "--batch-size", "1",
        "--max-jobs-per-run", "1",
        "--url-delay-min-seconds", "0", "--url-delay-max-seconds", "1",
        "--batch-delay-min-seconds", "2", "--batch-delay-max-seconds", "3",
        "--rate-limit-delay-min-seconds", "4", "--rate-limit-delay-max-seconds", "5",
    ])

    assert exit_code == 0
    assert [url.rsplit("/", 1)[1] for url in fetched] == ["2"]
    assert checklist.read_text().splitlines() == [
        "- [-] <https://www.linkedin.com/comm/jobs/view/1>",
        "- [x] <https://www.linkedin.com/comm/jobs/view/2>",
    ]
    assert "Attempted 1" in capsys.readouterr().out


def test_parse_command_reports_fatal_storage_failure(tmp_path, monkeypatch, response_factory, capsys):
    from roleblip.files import FileStorageError
    from roleblip.linkedin import page_fetcher
    from roleblip.linkedin.storage import JobStore
    from roleblip.util.capture_page import PageCaptureOutcome

    checklist = tmp_path / "jobs.md"
    checklist.write_text("- [ ] <https://www.linkedin.com/comm/jobs/view/123>\n")

    def capture(urls):
        for url in urls:
            yield PageCaptureOutcome(
                url=url, html=response_factory(url=url).text, status_code=200, final_url=url
            )

    monkeypatch.setattr(page_fetcher, "capture_pages", capture)
    monkeypatch.setattr(JobStore, "save_record", Mock(side_effect=FileStorageError("disk failure")))

    exit_code = main([
        "parse-jobs", "--input", str(checklist), "--output", str(tmp_path / "jobs.json"),
        "--cache-dir", str(tmp_path / "cache"),
    ])

    assert exit_code == 1
    assert "event=run_failed" in capsys.readouterr().err
    assert "- [ ]" in checklist.read_text()


def _write_inputs(
    tmp_path: Path,
    cv_name: str = "cv.txt",
    jd_name: str = "job.md",
) -> tuple[Path, Path]:
    cv_path = tmp_path / cv_name
    jd_path = tmp_path / jd_name
    cv_path.write_text("Python, data pipelines, and team leadership.", encoding="utf-8")
    jd_path.write_text("# Data Engineer\n\nRequired: Python.", encoding="utf-8")
    return cv_path, jd_path


def test_load_comparison_inputs_reads_utf8_text(tmp_path: Path) -> None:
    cv_path, jd_path = _write_inputs(tmp_path)

    cv_text, jd_text = load_comparison_inputs(cv_path, jd_path)

    assert cv_text == "Python, data pipelines, and team leadership."
    assert jd_text == "# Data Engineer\n\nRequired: Python."


def test_load_comparison_inputs_rejects_missing_file(tmp_path: Path) -> None:
    _, jd_path = _write_inputs(tmp_path)

    with pytest.raises(InputError):
        load_comparison_inputs(tmp_path / "missing.txt", jd_path)


def test_load_comparison_inputs_rejects_empty_file(tmp_path: Path) -> None:
    cv_path, jd_path = _write_inputs(tmp_path)
    cv_path.write_text(" \n ", encoding="utf-8")

    with pytest.raises(InputError):
        load_comparison_inputs(cv_path, jd_path)


@pytest.mark.parametrize(
    ("cv_name", "jd_name"),
    [("cv.docx", "job.md"), ("cv.txt", "job.html")],
)
def test_load_comparison_inputs_rejects_unsupported_extensions(
    tmp_path: Path,
    cv_name: str,
    jd_name: str,
) -> None:
    cv_path, jd_path = _write_inputs(tmp_path, cv_name, jd_name)

    with pytest.raises(InputError):
        load_comparison_inputs(cv_path, jd_path)


def test_load_comparison_inputs_rejects_unreadable_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cv_path, jd_path = _write_inputs(tmp_path)
    original_read_text = Path.read_text

    def read_text(
        path: Path,
        *args: object,
        **kwargs: object,
    ) -> str:
        if path == cv_path:
            raise PermissionError("access denied")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)

    with pytest.raises(InputError):
        load_comparison_inputs(cv_path, jd_path)


def test_main_rejects_invalid_input_without_starting_model(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import roleblip.cli as cli

    cv_path, jd_path = _write_inputs(tmp_path, "cv.docx", "job.md")

    def unexpected_model_call(awaitable: object) -> None:
        pytest.fail("invalid inputs must not start the model request")

    monkeypatch.setattr(cli.asyncio, "run", unexpected_model_call)

    result = main(["compare", "--cv", str(cv_path), "--jd", str(jd_path)])

    assert result != 0
    assert capsys.readouterr().err


def test_main_requires_both_input_arguments(tmp_path: Path) -> None:
    cv_path = tmp_path / "cv.txt"

    with pytest.raises(SystemExit) as error:
        main(["compare", "--cv", str(cv_path)])

    assert error.value.code == 2
def test_import_command_reports_result_and_uses_output_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import roleblip.gmail.auth as gmail_auth
    import roleblip.gmail.importer as gmail_import

    credentials = object()
    service = object()
    result = gmail_import.GmailImportResult(
        processed_messages=2,
        added_jobs=3,
        ignored_messages=0,
        already_processed_messages=0,
        unprocessed_message_ids=(),
    )
    output_path = tmp_path / "jobs.md"
    monkeypatch.setattr(gmail_auth, "get_gmail_credentials", lambda: credentials)
    monkeypatch.setattr(gmail_import, "build_gmail_service", lambda value: service)
    monkeypatch.setattr(
        gmail_import,
        "import_linkedin_alerts",
        lambda value, path: result,
    )

    exit_code = main(["import-linkedin-alerts", "--output", str(output_path)])

    assert exit_code == 0
    assert str(output_path) in capsys.readouterr().out


def test_import_command_reports_authentication_failure(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import roleblip.gmail.auth as gmail_auth
    from roleblip.gmail.auth import GmailAuthorizationError

    monkeypatch.setattr(
        gmail_auth,
        "get_gmail_credentials",
        lambda: (_ for _ in ()).throw(GmailAuthorizationError("consent required")),
    )

    exit_code = main(["import-linkedin-alerts"])

    captured = capsys.readouterr()
    assert exit_code != 0
    assert "consent required" in captured.err


@pytest.mark.parametrize("debug", [False, True])
def test_import_debug_reports_progress_on_fetch_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    debug: bool,
) -> None:
    import roleblip.gmail.auth as gmail_auth
    import roleblip.gmail.importer as gmail_import

    service = Mock()
    users = service.users.return_value
    users.labels.return_value.list.return_value.execute.return_value = {
        "labels": [{"id": "processed-id", "name": "RoleBlip-Processed"}]
    }
    users.messages.return_value.list.return_value.execute.return_value = {
        "messages": [{"id": "private-message"}]
    }
    users.messages.return_value.get.return_value.execute.side_effect = HttpError(
        Mock(status=403), b"quota"
    )
    monkeypatch.setattr(gmail_auth, "get_gmail_credentials", lambda: object())
    monkeypatch.setattr(gmail_import, "build_gmail_service", lambda _: service)
    args = ["import-linkedin-alerts", "--output", str(tmp_path / "jobs.md")]
    if debug:
        args.append("--debug")

    exit_code = main(args)

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "Could not fetch Gmail message" in captured.err
    if debug:
        trace_lines = [
            line for line in captured.err.splitlines() if line.startswith("event=")
        ]
        assert any(
            "event=failed" in line
            and "stage=fetch_message" in line
            and "listed=1" in line
            and "fetched=0" in line
            for line in trace_lines
        )
        assert "private-message" not in "\n".join(trace_lines)
    else:
        assert "event=" not in captured.err


@pytest.mark.parametrize("debug", [False, True])
def test_import_debug_reports_parser_summary_only_when_enabled(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    debug: bool,
) -> None:
    import roleblip.gmail.auth as gmail_auth
    import roleblip.gmail.importer as gmail_import

    message = EmailMessage()
    message["From"] = "jobalerts-noreply@linkedin.com"
    message.set_content("https://example.com/private-path")
    service = Mock()
    users = service.users.return_value
    users.labels.return_value.list.return_value.execute.return_value = {
        "labels": [{"id": "processed-id", "name": "RoleBlip-Processed"}]
    }
    users.messages.return_value.list.return_value.execute.return_value = {
        "messages": [{"id": "private-message"}]
    }
    users.messages.return_value.get.return_value.execute.return_value = {
        "labelIds": [],
        "raw": base64.urlsafe_b64encode(message.as_bytes()).decode(),
    }
    monkeypatch.setattr(gmail_auth, "get_gmail_credentials", lambda: object())
    monkeypatch.setattr(gmail_import, "build_gmail_service", lambda _: service)
    args = ["import-linkedin-alerts", "--output", str(tmp_path / "jobs.md")]
    if debug:
        args.append("--debug")

    assert main(args) == 1

    captured = capsys.readouterr()
    summaries = [
        line for line in captured.err.splitlines() if line.startswith("event=parser_summary")
    ]
    if debug:
        assert len(summaries) == 1
        assert "candidates=1" in summaries[0]
        assert "rejected_host=1" in summaries[0]
        assert "example.com" not in summaries[0]
        assert "private-message" not in summaries[0]
    else:
        assert not summaries


def test_compare_command_still_runs_the_existing_comparison(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import roleblip.comparison as comparison

    cv_path, jd_path = _write_inputs(tmp_path)

    async def compare_texts(cv_text: str, jd_text: str) -> str:
        assert cv_text
        assert jd_text
        return "comparison report"

    monkeypatch.setattr(comparison, "compare_texts", compare_texts)

    exit_code = main(["compare", "--cv", str(cv_path), "--jd", str(jd_path)])

    assert exit_code == 0
    assert capsys.readouterr().out.strip() == "comparison report"


def _job_record(job_id: str, about_the_job: str | None = "Required: Python.") -> dict:
    return {
        "source_content": {
            "job_id": job_id,
            "title": "Developer",
            "company": "Example",
            "about_the_job": about_the_job,
        }
    }


def test_compare_command_resolves_job_id_from_default_jobs_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import roleblip.cli as cli
    import roleblip.comparison as comparison

    cv_path, _ = _write_inputs(tmp_path)
    jobs_path = tmp_path / "jobs.json"
    jobs_path.write_text(json.dumps([_job_record("123")]), encoding="utf-8")
    monkeypatch.setattr(cli, "DEFAULT_JOBS_FILE", jobs_path, raising=False)
    received: list[tuple[str, str]] = []

    async def compare_texts(cv_text: str, jd_text: str) -> str:
        received.append((cv_text, jd_text))
        return "comparison report"

    monkeypatch.setattr(comparison, "compare_texts", compare_texts)

    exit_code = main(["compare", "--cv", str(cv_path), "--job-id", "123"])

    assert exit_code == 0
    assert received == [
        ("Python, data pipelines, and team leadership.", "Required: Python.")
    ]
    assert capsys.readouterr().out.strip() == "comparison report"


def test_compare_command_uses_custom_jobs_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import roleblip.comparison as comparison

    cv_path, _ = _write_inputs(tmp_path)
    jobs_path = tmp_path / "custom-jobs.json"
    jobs_path.write_text(
        json.dumps([_job_record("456", "Required: SQL.")]),
        encoding="utf-8",
    )
    received: list[tuple[str, str]] = []

    async def compare_texts(cv_text: str, jd_text: str) -> str:
        received.append((cv_text, jd_text))
        return "comparison report"

    monkeypatch.setattr(comparison, "compare_texts", compare_texts)

    exit_code = main([
        "compare",
        "--cv",
        str(cv_path),
        "--job-id",
        "456",
        "--jobs-file",
        str(jobs_path),
    ])

    assert exit_code == 0
    assert received == [
        ("Python, data pipelines, and team leadership.", "Required: SQL.")
    ]


@pytest.mark.parametrize(
    "records",
    [
        None,
        "{invalid JSON",
        json.dumps([_job_record("other")]),
        json.dumps([_job_record("123"), _job_record("123")]),
        json.dumps([_job_record("123", " \n ")]),
    ],
)
def test_compare_command_rejects_unusable_job_id_without_starting_model(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    records: str | None,
) -> None:
    import roleblip.cli as cli

    cv_path, _ = _write_inputs(tmp_path)
    jobs_path = tmp_path / "jobs.json"
    if records is not None:
        jobs_path.write_text(records, encoding="utf-8")

    def unexpected_model_call(awaitable: object) -> None:
        pytest.fail("invalid stored jobs must not start a model request")

    monkeypatch.setattr(cli.asyncio, "run", unexpected_model_call)

    exit_code = main([
        "compare",
        "--cv",
        str(cv_path),
        "--job-id",
        "123",
        "--jobs-file",
        str(jobs_path),
    ])

    assert exit_code == 2
    assert capsys.readouterr().err


def test_compare_command_rejects_jobs_file_with_local_jd(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cv_path, jd_path = _write_inputs(tmp_path)

    exit_code = main([
        "compare",
        "--cv",
        str(cv_path),
        "--jd",
        str(jd_path),
        "--jobs-file",
        str(tmp_path / "jobs.json"),
    ])

    assert exit_code == 2
    assert "only be used with --job-id" in capsys.readouterr().err


def test_import_help_matches_the_runbook(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as error:
        main(["import-linkedin-alerts", "--help"])

    help_text = " ".join(capsys.readouterr().out.split())
    assert error.value.code == 0
    assert "import-linkedin-alerts" in help_text
    assert "--output" in help_text
    assert "--debug" in help_text
    assert "repository-root checklist" in help_text
