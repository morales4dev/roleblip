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
from roleblip.linkedin import job_parser
from roleblip.linkedin.models import JobDescription
from roleblip.linkedin.storage import DEFAULT_CACHE_DIR, JobStore


class ParseInputError(ValueError):
    """Report invalid parser configuration, checklist input, or path aliases."""


class ParseOptions(BaseModel):
    """Validate explicit operation paths and the permitted batch-size range."""

    model_config = ConfigDict(strict=True)

    input_path: Path
    output_path: Path
    cache_dir: Path = DEFAULT_CACHE_DIR
    batch_size: int = Field(default=10, ge=1, le=10)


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
    batch_size: int = 10,
    cache_dir: Path | None = None,
    diagnostic: Callable[[str], None] | None = None,
) -> ParseResult:
    """Process pending jobs with paced batches and durable per-job progress."""
    try:
        options = ParseOptions(
            input_path=input_path, output_path=output_path, batch_size=batch_size,
            cache_dir=DEFAULT_CACHE_DIR if cache_dir is None else cache_dir,
        )
    except ValidationError as error:
        raise ParseInputError(
            "Parser paths must be Paths and batch size an integer from 1 to 10."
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
    selected = state.pending[:100]
    entry_by_id = {entry.job_link.job_id: entry for entry in selected}
    attempted = saved = failed = 0
    for start in range(0, len(selected), options.batch_size):
        batch = selected[start:start + options.batch_size]
        job_parser.report_event(
            f"event=batch_started batch={start // options.batch_size + 1} jobs={len(batch)}", diagnostic
        )
        for outcome in job_parser.parse_job_batch(
            [entry.job_link.url for entry in batch], store, diagnostic=diagnostic
        ):
            attempted += 1
            if outcome.error is not None:
                failed += 1
                mark = "e"
            else:
                if outcome.content is None:
                    raise RuntimeError("Parser returned success without job content.")
                store.save_record(JobDescription(source_content=outcome.content))
                saved += 1
                mark = "x"
            _persist_states(options.input_path, state, {entry_by_id[outcome.job_id].line_index: mark})
            job_parser.report_event(
                f"event=job_committed job_id={outcome.job_id} state={mark}"
                f" attempted={attempted} saved={saved} failed={failed}", diagnostic,
            )
        if start + options.batch_size < len(selected):
            delay = job_parser.random.uniform(300, 2700)
            job_parser.report_event(f"event=cooldown kind=between_batches seconds={delay:.3f}", diagnostic)
            job_parser.time.sleep(delay)
    skipped = 0
    if attempted == 100 and len(state.pending) > 100:
        skipped_entries = state.pending[100:]
        _persist_states(options.input_path, state, {entry.line_index: "-" for entry in skipped_entries})
        skipped = len(skipped_entries)
    result = ParseResult(attempted, saved, failed, skipped, state.reconciled)
    job_parser.report_event(
        f"event=run_complete attempted={attempted} saved={saved} failed={failed}"
        f" skipped={skipped} reconciled={state.reconciled}", diagnostic,
    )
    return result
