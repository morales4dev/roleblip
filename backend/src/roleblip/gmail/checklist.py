import os
import re
import tempfile
from pathlib import Path

from roleblip.gmail.links import LinkedInJobLink, parse_linkedin_job_url

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CHECKLIST_PATH = REPOSITORY_ROOT / ".linkedin-jobs.md"
_CHECKLIST_ENTRY_PATTERN = re.compile(r"^- \[(?P<checked>[ xX])\] <(?P<url>[^<>]+)>$")


class ChecklistFormatError(ValueError):
    """Raised when checklist entries cannot be parsed unambiguously."""

    pass


class ChecklistStorageError(OSError):
    """Raised when the checklist cannot be read, written, or cleaned up."""

    pass


def append_new_jobs(
    checklist_path: Path,
    job_links: list[LinkedInJobLink],
) -> int:
    """Atomically append unseen job IDs while preserving entries, and return the number added."""
    if not job_links:
        return 0

    content = _read_checklist(checklist_path)
    existing_job_ids = _existing_job_ids(content)
    new_links: list[LinkedInJobLink] = []

    for job_link in job_links:
        parsed_link = parse_linkedin_job_url(job_link.url)
        if parsed_link is None or parsed_link.job_id != job_link.job_id:
            raise ChecklistFormatError(
                f"Invalid LinkedIn job link for ID {job_link.job_id}."
            )
        if job_link.job_id not in existing_job_ids:
            existing_job_ids.add(job_link.job_id)
            new_links.append(job_link)

    if not new_links:
        return 0

    newline = "\r\n" if "\r\n" in content else "\n"
    updated_content = content
    if updated_content and not updated_content.endswith(("\n", "\r")):
        updated_content += newline
    updated_content += "".join(
        f"- [ ] <{job_link.url}>{newline}" for job_link in new_links
    )
    _write_checklist_atomically(checklist_path, updated_content)
    return len(new_links)


def _read_checklist(checklist_path: Path) -> str:
    try:
        with checklist_path.open("r", encoding="utf-8", newline="") as checklist:
            return checklist.read()
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeError) as exc:
        raise ChecklistStorageError(
            f"Could not read checklist {checklist_path}."
        ) from exc


def _existing_job_ids(content: str) -> set[str]:
    job_ids: set[str] = set()
    for line in content.splitlines():
        if not line.startswith("- ["):
            continue
        match = _CHECKLIST_ENTRY_PATTERN.fullmatch(line)
        if match is None:
            raise ChecklistFormatError(
                f"Checklist contains an ambiguous entry: {line!r}."
            )
        job_link = parse_linkedin_job_url(match.group("url"))
        if job_link is None:
            raise ChecklistFormatError(
                f"Checklist contains an unsupported LinkedIn link: {line!r}."
            )
        job_ids.add(job_link.job_id)
    return job_ids


def _write_checklist_atomically(checklist_path: Path, content: str) -> None:
    descriptor: int | None = None
    temporary_path: str | None = None
    try:
        descriptor, temporary_path = tempfile.mkstemp(
            prefix=f".{checklist_path.name}.", dir=checklist_path.parent
        )
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as checklist:
            descriptor = None
            os.fchmod(checklist.fileno(), 0o600)
            checklist.write(content)
            checklist.flush()
            os.fsync(checklist.fileno())
        os.replace(temporary_path, checklist_path)
    except OSError as exc:
        raise ChecklistStorageError(
            f"Could not save checklist {checklist_path}."
        ) from exc
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if temporary_path is not None and os.path.exists(temporary_path):
            try:
                os.unlink(temporary_path)
            except OSError as exc:
                raise ChecklistStorageError(
                    f"Could not remove temporary checklist {temporary_path}."
                ) from exc
