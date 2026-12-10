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
