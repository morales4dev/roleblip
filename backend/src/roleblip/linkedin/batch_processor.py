"""Coordinate checklist progress and cumulative job-record storage."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from roleblip.files import FileStorageError, write_text_atomically
from roleblip.gmail.checklist import (
    ChecklistEntry,
    ChecklistFormatError,
    parse_checklist,
    update_checklist_states,
    write_checklist,
)
from roleblip.linkedin import job_parser, page_fetcher
from roleblip.linkedin.models import JobDescription, JobMetadata
from roleblip.linkedin.settings import ParserSettings
from roleblip.linkedin.storage import DEFAULT_CACHE_DIR, JobStore


class ParseInputError(ValueError):
    """Report invalid parser configuration, checklist input, or path aliases."""


class ParseOptions(BaseModel):
    """Validate parser paths and settings before processing."""

    model_config = ConfigDict(strict=True, extra="forbid")

    input_path: Path
    output_path: Path
    cache_dir: Path = DEFAULT_CACHE_DIR
    settings: ParserSettings = Field(default_factory=ParserSettings)


@dataclass(frozen=True)
class ParseResult:
    """Summarize attempted, saved, failed, skipped, and reconciled jobs."""

    attempted: int
    saved: int
    failed: int
    skipped: int
    reconciled: int


@dataclass
class _RunState:
    content: str
    pending: list[ChecklistEntry]
    reconciled: int


def _paths_alias(left: Path, right: Path) -> bool:
    try:
        return left.resolve() == right.resolve() or (
            left.exists() and right.exists() and left.samefile(right)
        )
    except OSError as error:
        raise FileStorageError("Could not compare persistent file paths.") from error


def _prepare_run(input_path: Path, store: JobStore) -> _RunState:
    try:
        with input_path.open("r", encoding="utf-8", newline="") as stream:
            content = stream.read()
    except (OSError, UnicodeError) as error:
        raise ParseInputError(f"Could not read checklist {input_path}.") from error
    try:
        entries = parse_checklist(content)
    except ChecklistFormatError as error:
        raise ParseInputError("Checklist contains an invalid job entry.") from error
    ids = [entry.job_link.job_id for entry in entries]
    if len(ids) != len(set(ids)):
        raise ParseInputError("Checklist contains duplicate job IDs.")
    if _paths_alias(input_path, store.output_path):
        raise ParseInputError("Input and output paths alias one another.")
    for entry in entries:
        page = store.page_path(entry.job_link.job_id)
        if _paths_alias(page, input_path) or _paths_alias(page, store.output_path):
            raise ParseInputError("Cache page paths alias input or output.")
        if entry.state in {"x", "X"} and entry.job_link.job_id not in store.saved_ids:
            raise FileStorageError(
                f"Completed job {entry.job_link.job_id} is missing from the selected output."
            )
    reconciled = {
        entry.line_index: "x"
        for entry in entries
        if entry.state == " " and entry.job_link.job_id in store.saved_ids
    }
    if reconciled:
        content = update_checklist_states(content, reconciled)
        write_checklist(input_path, content)
    pending = [
        entry for entry in reversed(entries)
        if entry.state == " " and entry.job_link.job_id not in store.saved_ids
    ]
    return _RunState(content, pending, len(reconciled))


def _persist_states(input_path: Path, state: _RunState, states: dict[int, str]) -> None:
    updated = update_checklist_states(state.content, states)
    write_checklist(input_path, updated)
    state.content = updated


def parse_jobs(
    input_path: Path,
    output_path: Path,
    *,
    settings: ParserSettings | None = None,
    cache_dir: Path | None = None,
    diagnostic: Callable[[str], None] | None = None,
) -> ParseResult:
    """Process pending jobs with paced batches and durable per-job progress."""
    try:
        options = ParseOptions(
            input_path=input_path,
            output_path=output_path,
            cache_dir=DEFAULT_CACHE_DIR if cache_dir is None else cache_dir,
            settings=ParserSettings() if settings is None else settings,
        )
    except ValidationError as error:
        raise ParseInputError(
            "Parser paths and throughput/pacing settings are invalid."
        ) from error
    if _paths_alias(options.input_path, options.output_path):
        raise ParseInputError("Input and output paths alias one another.")
    store = JobStore(options.output_path, options.cache_dir)
    state = _prepare_run(options.input_path, store)
    if not options.output_path.exists():
        write_text_atomically(options.output_path, "[]\n")
    job_parser.report_event(
        f"event=run_started pending={len(state.pending)} reconciled={state.reconciled}", diagnostic
    )
    selected = state.pending[:options.settings.max_jobs_per_run]
    attempted = saved = failed = 0
    fetcher = page_fetcher.LinkedInPageFetcher(
        store,
        settings=options.settings,
        diagnostic=diagnostic,
    )
    capture_outcomes = fetcher.fetch([entry.job_link for entry in selected])
    if len(capture_outcomes) != len(selected):
        raise RuntimeError("Fetcher did not return one outcome for every selected job.")
    selected_ids = [entry.job_link.job_id for entry in selected]
    outcome_ids = [outcome.job_id for outcome in capture_outcomes]
    if outcome_ids != selected_ids:
        raise RuntimeError("Fetcher outcomes did not preserve job identity and order.")

    for entry, capture in zip(selected, capture_outcomes, strict=True):
        job_id = entry.job_link.job_id
        attempted += 1
        if not isinstance(capture, page_fetcher.PageReady):
            failed += 1
            mark = "e"
        else:
            parsed = job_parser.parse_job(job_id, store, diagnostic=diagnostic)
            if parsed.error is not None:
                failed += 1
                mark = "e"
                job_parser.report_event(
                    f"event=job_parsed job_id={job_id} status=KO reason={parsed.error}",
                    diagnostic,
                    error=True,
                )
            else:
                if parsed.content is None or parsed.parser_id is None:
                    raise RuntimeError(
                        "Parser returned success without content and parser identifier."
                    )
                store.save_record(
                    JobDescription(
                        source_content=parsed.content,
                        metadata=JobMetadata(parser=parsed.parser_id),
                    )
                )
                saved += 1
                mark = "x"
        _persist_states(options.input_path, state, {entry.line_index: mark})
        job_parser.report_event(
            f"event=job_committed job_id={job_id} state={mark}"
            f" attempted={attempted} saved={saved} failed={failed}", diagnostic,
        )
    skipped = 0
    if (
        attempted == options.settings.max_jobs_per_run
        and len(state.pending) > options.settings.max_jobs_per_run
    ):
        skipped_entries = state.pending[options.settings.max_jobs_per_run:]
        _persist_states(options.input_path, state, {entry.line_index: "-" for entry in skipped_entries})
        skipped = len(skipped_entries)
    result = ParseResult(attempted, saved, failed, skipped, state.reconciled)
    job_parser.report_event(
        f"event=run_complete attempted={attempted} saved={saved} failed={failed}"
        f" skipped={skipped} reconciled={state.reconciled}", diagnostic,
    )
    return result
