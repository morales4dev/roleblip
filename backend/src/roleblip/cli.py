"""Command-line entry point for RoleBlip."""

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Sequence

from pydantic import TypeAdapter, ValidationError

from roleblip.linkedin.models import JobDescription
from roleblip.linkedin.settings import ParserSettings

_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_JOBS_FILE = _REPO_ROOT / "datasets" / "jobs.json"
_JOB_RECORDS = TypeAdapter(list[JobDescription])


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


def _read_job_description(job_id: str, jobs_path: Path) -> str:
    try:
        jobs = _JOB_RECORDS.validate_python(
            json.loads(jobs_path.read_text(encoding="utf-8"))
        )
    except (OSError, UnicodeError, json.JSONDecodeError, ValidationError) as error:
        raise InputError(f"Unable to read a valid job collection: {jobs_path}") from error

    matches = [
        job.source_content
        for job in jobs
        if job.source_content.job_id == job_id
    ]
    if not matches:
        raise InputError(f"Job ID {job_id!r} was not found in {jobs_path}")
    if len(matches) > 1:
        raise InputError(f"Job ID {job_id!r} is ambiguous in {jobs_path}")

    about_the_job = matches[0].about_the_job
    if about_the_job is None or not about_the_job.strip():
        raise InputError(f"Job ID {job_id!r} has no job description in {jobs_path}")
    return about_the_job


def load_comparison_inputs(
    cv_path: Path,
    jd_path: Path | None = None,
    *,
    job_id: str | None = None,
    jobs_file: Path | None = None,
) -> tuple[str, str]:
    """Read and validate one CV and exactly one job-description source."""
    if (jd_path is None) == (job_id is None):
        raise InputError("Provide exactly one of --jd or --job-id")
    if jobs_file is not None and job_id is None:
        raise InputError("--jobs-file can only be used with --job-id")

    cv_text = _read_input(cv_path, ".txt", "CV")
    if jd_path is not None:
        jd_text = _read_input(jd_path, ".md", "Job description")
    else:
        jd_text = _read_job_description(job_id, jobs_file or DEFAULT_JOBS_FILE)
    return cv_text, jd_text


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="roleblip")
    subparsers = parser.add_subparsers(dest="command", required=True)
    compare_parser = subparsers.add_parser(
        "compare",
        help="Compare a CV with a Markdown job description or stored job ID",
    )
    compare_parser.add_argument("--cv", required=True, type=Path, help="Path to a CV .txt file")
    jd_source = compare_parser.add_mutually_exclusive_group(required=True)
    jd_source.add_argument(
        "--jd",
        type=Path,
        help="Path to a job-description .md file",
    )
    jd_source.add_argument(
        "--job-id",
        help="Job ID in the repository's datasets/jobs.json file",
    )
    compare_parser.add_argument(
        "--jobs-file",
        type=Path,
        help="Jobs JSON path (only with --job-id; defaults to repository datasets/jobs.json)",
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
        "--batch-size", type=int, help="URLs per batch, from 1 to 10 (default: 10)"
    )
    job_parser.add_argument(
        "--cache-dir", type=Path, help="HTML cache folder (default: repository-root datasets/cache)"
    )
    job_parser.add_argument(
        "--max-jobs-per-run", type=int, help="Maximum pending jobs attempted in one run (default: 100)"
    )
    job_parser.add_argument(
        "--url-delay-min-seconds",
        type=float,
        help="Minimum delay between network fetches in a batch (default: 60)",
    )
    job_parser.add_argument(
        "--url-delay-max-seconds",
        type=float,
        help="Maximum delay between network fetches in a batch (default: 240)",
    )
    job_parser.add_argument(
        "--batch-delay-min-seconds",
        type=float,
        help="Minimum delay between network-active batches (default: 300)",
    )
    job_parser.add_argument(
        "--batch-delay-max-seconds",
        type=float,
        help="Maximum delay between network-active batches (default: 2700)",
    )
    job_parser.add_argument(
        "--rate-limit-delay-min-seconds",
        type=float,
        help="Minimum fallback cooldown after HTTP 429 (default: 900)",
    )
    job_parser.add_argument(
        "--rate-limit-delay-max-seconds",
        type=float,
        help="Maximum fallback cooldown after HTTP 429 (default: 1800)",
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
    input_path: Path,
    output_path: Path,
    cache_dir: Path | None,
    settings: ParserSettings,
) -> int:
    from roleblip.files import FileStorageError
    from roleblip.gmail.checklist import ChecklistStorageError
    from roleblip.linkedin import ParseInputError, parse_jobs
    from roleblip.util.capture_page import PageCaptureError

    try:
        result = parse_jobs(
            input_path,
            output_path,
            cache_dir=cache_dir,
            settings=settings,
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
        settings_values = {
            "batch_size": args.batch_size,
            "max_jobs_per_run": args.max_jobs_per_run,
            "url_delay_min_seconds": args.url_delay_min_seconds,
            "url_delay_max_seconds": args.url_delay_max_seconds,
            "batch_delay_min_seconds": args.batch_delay_min_seconds,
            "batch_delay_max_seconds": args.batch_delay_max_seconds,
            "rate_limit_delay_min_seconds": args.rate_limit_delay_min_seconds,
            "rate_limit_delay_max_seconds": args.rate_limit_delay_max_seconds,
        }
        try:
            settings = ParserSettings(
                **{
                    key: value
                    for key, value in settings_values.items()
                    if value is not None
                }
            )
        except ValidationError as error:
            _write_diagnostic(
                f"event=run_failed kind=input detail={str(error)!r}"
            )
            return 2
        return _run_job_parse(
            args.input,
            args.output,
            args.cache_dir,
            settings,
        )

    try:
        cv_text, jd_text = load_comparison_inputs(
            args.cv,
            args.jd,
            job_id=args.job_id,
            jobs_file=args.jobs_file,
        )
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
