from pathlib import Path

import pytest

from roleblip.cli import InputError, load_comparison_inputs, main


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


def test_import_help_matches_the_runbook(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as error:
        main(["import-linkedin-alerts", "--help"])

    help_text = " ".join(capsys.readouterr().out.split())
    assert error.value.code == 0
    assert "import-linkedin-alerts" in help_text
    assert "--output" in help_text
    assert "repository-root checklist" in help_text
