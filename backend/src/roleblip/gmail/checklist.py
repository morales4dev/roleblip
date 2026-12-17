import re
from dataclasses import dataclass
from pathlib import Path

from roleblip.files import FileStorageError, write_text_atomically
from roleblip.gmail.links import LinkedInJobLink, parse_linkedin_job_url

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CHECKLIST_PATH = REPOSITORY_ROOT / ".linkedin-jobs.md"
_CHECKLIST_ENTRY_PATTERN = re.compile(r"^- \[(?P<checked>[ xXe-])\] <(?P<url>[^<>]+)>$")


class ChecklistFormatError(ValueError):
    """Raised when checklist entries cannot be parsed unambiguously."""

    pass


class ChecklistStorageError(OSError):
    """Raised when the checklist cannot be read, written, or cleaned up."""

    pass


@dataclass(frozen=True)
class ChecklistEntry:
    """Locate a validated job link and its state within the original checklist."""

    line_index: int
    state: str
    job_link: LinkedInJobLink


def parse_checklist(content: str) -> list[ChecklistEntry]:
    """Read supported checklist states without altering links or unrelated text."""
    entries: list[ChecklistEntry] = []
    for line_index, line in enumerate(content.splitlines()):
        if not line.startswith("- ["):
            continue
        match = _CHECKLIST_ENTRY_PATTERN.fullmatch(line)
        if match is None:
            raise ChecklistFormatError(f"Checklist contains an ambiguous entry: {line!r}.")
        job_link = parse_linkedin_job_url(match.group("url"))
        if job_link is None:
            raise ChecklistFormatError(f"Checklist contains an unsupported LinkedIn link: {line!r}.")
        entries.append(ChecklistEntry(line_index, match.group("checked"), job_link))
    return entries


def update_checklist_states(content: str, states: dict[int, str]) -> str:
    """Change selected states while preserving the original checklist text."""
    entries = {entry.line_index: entry for entry in parse_checklist(content)}
    lines = content.splitlines(keepends=True)
    for line_index, state in states.items():
        if line_index not in entries or state not in {" ", "x", "X", "e", "-"}:
            raise ChecklistFormatError("Invalid checklist state update.")
        lines[line_index] = lines[line_index][:3] + state + lines[line_index][4:]
    return "".join(lines)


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
    write_checklist(checklist_path, updated_content)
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
    return {entry.job_link.job_id for entry in parse_checklist(content)}


def write_checklist(checklist_path: Path, content: str) -> None:
    """Durably replace checklist text while reporting operation-specific errors."""
    try:
        write_text_atomically(checklist_path, content)
    except FileStorageError as exc:
        raise ChecklistStorageError(
            f"Could not save checklist {checklist_path}."
        ) from exc
