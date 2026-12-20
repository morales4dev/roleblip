"""Retain raw pages and the cumulative successful job collection."""

import json
import re
from pathlib import Path

from pydantic import JsonValue, TypeAdapter, ValidationError

from roleblip.files import FileStorageError, write_text_atomically
from roleblip.linkedin.models import JobDescription, validate_job_content

DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[4] / "datasets" / "cache"
_RECORDS = TypeAdapter(list[dict[str, JsonValue]])


def _unique_json_object(pairs: list[tuple[str, JsonValue]]) -> dict[str, JsonValue]:
    result: dict[str, JsonValue] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member.")
        result[key] = value
    return result


class JobStore:
    """Load existing successes and commit individual pages and new job records."""

    def __init__(self, output_path: Path, cache_dir: Path) -> None:
        """Validate existing persistent state without rebuilding or discarding it."""
        self.output_path = output_path
        self.cache_dir = cache_dir
        if not output_path.parent.is_dir() or output_path.is_symlink():
            raise FileStorageError("Output requires an existing parent and a regular destination.")
        if cache_dir.exists() and not cache_dir.is_dir():
            raise FileStorageError("Cache folder is not a directory.")
        try:
            content = output_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            self.records: list[dict[str, JsonValue]] = []
        except (OSError, UnicodeError) as error:
            raise FileStorageError(f"Could not read output {output_path}.") from error
        else:
            try:
                self.records = _RECORDS.validate_python(
                    json.loads(content, object_pairs_hook=_unique_json_object)
                )
                json.dumps(self.records, allow_nan=False)
            except (ValidationError, ValueError) as error:
                raise FileStorageError(f"Invalid job array in {output_path}.") from error
        self.saved_ids: set[str] = set()
        for record in self.records:
            try:
                job = JobDescription.model_validate(record)
            except ValidationError as error:
                raise FileStorageError("Invalid previously saved job record.") from error
            job_id = job.source_content.job_id
            if not re.fullmatch(r"[0-9]+", job_id) or validate_job_content(job.source_content) != "OK":
                raise FileStorageError("Invalid previously saved successful job content.")
            if job_id in self.saved_ids:
                raise FileStorageError(f"Duplicate saved job ID {job_id}.")
            self.saved_ids.add(job_id)

    def page_path(self, job_id: str) -> Path:
        """Return a safe per-ID HTML path, rejecting links outside the cache."""
        if not re.fullmatch(r"[0-9]+", job_id):
            raise FileStorageError("Unsafe cache job ID.")
        path = self.cache_dir / f"{job_id}.html"
        if path.is_symlink():
            raise FileStorageError(f"Cache page {job_id} is a symbolic link.")
        return path

    def read_page(self, job_id: str) -> str | None:
        """Read cached HTML, distinguishing absence from storage failure."""
        path = self.page_path(job_id)
        try:
            return path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except (OSError, UnicodeError) as error:
            raise FileStorageError(f"Could not read cached job {job_id}.") from error

    def save_page(self, job_id: str, html: str) -> None:
        """Durably cache a retrieved page without replacing an existing one."""
        path = self.page_path(job_id)
        if path.exists():
            raise FileStorageError(f"Cached job {job_id} already exists.")
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        except OSError as error:
            raise FileStorageError("Could not create cache folder.") from error
        write_text_atomically(path, html)

    def save_record(self, record: JobDescription) -> None:
        """Append one accepted record without changing previously stored objects."""
        job_id = record.source_content.job_id
        if record.metadata is None:
            raise FileStorageError("Cannot save a job record without parser metadata.")
        if job_id in self.saved_ids:
            raise FileStorageError(f"Job {job_id} is already saved.")
        if not re.fullmatch(r"[0-9]+", job_id) or validate_job_content(record.source_content) != "OK":
            raise FileStorageError("Cannot save a semantically invalid job as successful.")
        try:
            new_record = _RECORDS.validate_python([record.model_dump(mode="json")])[0]
            updated = [*self.records, new_record]
            serialized = json.dumps(updated, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        except (ValidationError, ValueError) as error:
            raise FileStorageError("Cannot serialize the accumulated job collection.") from error
        write_text_atomically(self.output_path, serialized)
        self.records = updated
        self.saved_ids.add(job_id)
