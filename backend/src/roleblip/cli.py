"""Command-line entry point for RoleBlip."""

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Sequence


class InputError(Exception):
    """Raised when a comparison input cannot be used."""


def _read_input(path: Path, expected_suffix: str, label: str) -> str:
    if path.suffix.lower() != expected_suffix:
        raise InputError(f"{label} file must use the {expected_suffix} extension")

    try:
        if not path.is_file():
            raise InputError(f"{label} file does not exist or is not a file: {path}")
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise InputError(f"Unable to read {label} file: {path}") from error

    if not text.strip():
        raise InputError(f"{label} file is empty: {path}")

    return text


def load_comparison_inputs(cv_path: Path, jd_path: Path) -> tuple[str, str]:
    """Read and validate the user's CV and job-description files."""
    cv_text = _read_input(cv_path, ".txt", "CV")
    jd_text = _read_input(jd_path, ".md", "Job description")
    return cv_text, jd_text


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="roleblip")
    subparsers = parser.add_subparsers(dest="command", required=True)
    compare_parser = subparsers.add_parser(
        "compare",
        help="Compare a CV with a saved Markdown job description",
    )
    compare_parser.add_argument("--cv", required=True, type=Path, help="Path to a CV .txt file")
    compare_parser.add_argument(
        "--jd",
        required=True,
        type=Path,
        help="Path to a job-description .md file",
    )
    import_parser = subparsers.add_parser(
        "import-linkedin-alerts",
        help="Import LinkedIn job-alert links from Gmail",
    )
    import_parser.add_argument(
        "--output",
        type=Path,
        help="Checklist output path (defaults to the repository-root checklist)",
    )
    import_parser.add_argument(
        "--debug",
        action="store_true",
        help="Print privacy-conscious import progress to standard error",
    )
    job_parser = subparsers.add_parser("parse-jobs", help="Parse pending imported LinkedIn job links")
    job_parser.add_argument("--input", required=True, type=Path, help="Importer checklist path")
    job_parser.add_argument("--output", required=True, type=Path, help="Cumulative JSON output path")
    job_parser.add_argument(
        "--batch-size", type=int, default=10, help="URLs per batch, from 1 to 10 (default: 10)"
    )
    job_parser.add_argument(
        "--cache-dir", type=Path, help="HTML cache folder (default: repository-root datasets/cache)"
    )
    return parser


def _write_diagnostic(event: str) -> None:
    print(event, file=sys.stderr)


def _run_gmail_import(output_path: Path | None, debug: bool = False) -> int:
    from roleblip.gmail.auth import (
        GmailAuthorizationError,
        get_gmail_credentials,
    )
    from roleblip.gmail.checklist import DEFAULT_CHECKLIST_PATH
    from roleblip.gmail.importer import (
        GmailImportError,
        build_gmail_service,
        import_linkedin_alerts,
    )

    checklist_path = output_path or DEFAULT_CHECKLIST_PATH
    try:
        credentials = get_gmail_credentials()
        service = build_gmail_service(credentials)
        if debug:
            result = import_linkedin_alerts(
                service, checklist_path, diagnostic=_write_diagnostic
            )
        else:
            result = import_linkedin_alerts(service, checklist_path)
    except (GmailAuthorizationError, GmailImportError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(
        f"Added {result.added_jobs} new job(s); processed "
        f"{result.processed_messages} message(s); ignored "
        f"{result.ignored_messages} unrelated message(s). Checklist: {checklist_path}"
    )
    for message_id in result.unprocessed_message_ids:
        print(
            f"Warning: Gmail message {message_id} had no supported LinkedIn job links "
            "and remains unprocessed.",
            file=sys.stderr,
        )
    return 1 if result.unprocessed_message_ids else 0


def _run_job_parse(
    input_path: Path, output_path: Path, batch_size: int, cache_dir: Path | None
) -> int:
    from roleblip.files import FileStorageError
    from roleblip.gmail.checklist import ChecklistStorageError
    from roleblip.linkedin import ParseInputError, parse_jobs
    from roleblip.util.capture_page import PageCaptureError

    try:
        result = parse_jobs(
            input_path, output_path, batch_size=batch_size, cache_dir=cache_dir,
            diagnostic=_write_diagnostic,
        )
    except ParseInputError as error:
        _write_diagnostic(f"event=run_failed kind=input detail={str(error)!r}")
        return 2
    except PageCaptureError as error:
        _write_diagnostic(f"event=run_failed kind=browser detail={str(error)!r}")
        return 1
    except (FileStorageError, ChecklistStorageError) as error:
        _write_diagnostic(f"event=run_failed kind=storage detail={str(error)!r}")
        return 1
    print(
        f"Attempted {result.attempted}; saved {result.saved}; failed {result.failed}; "
        f"skipped {result.skipped}; reconciled {result.reconciled}. Output: {output_path}"
    )
    return 1 if result.failed else 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the RoleBlip CLI."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "import-linkedin-alerts":
        return _run_gmail_import(args.output, debug=args.debug)
    if args.command == "parse-jobs":
        return _run_job_parse(args.input, args.output, args.batch_size, args.cache_dir)

    try:
        cv_text, jd_text = load_comparison_inputs(args.cv, args.jd)
    except InputError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    from roleblip.comparison import ComparisonError, compare_texts

    try:
        report = asyncio.run(compare_texts(cv_text, jd_text))
    except ComparisonError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
