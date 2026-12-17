"""Extract LinkedIn source content without import-time side effects."""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass

from bs4 import BeautifulSoup

from roleblip.files import FileStorageError
from roleblip.linkedin.models import LinkedInJobContent, validate_job_content
from roleblip.linkedin.storage import JobStore

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class JobParseOutcome:
    """Represent parsed job content or an explicit extraction failure."""

    job_id: str
    content: LinkedInJobContent | None = None
    error: str | None = None


def report_event(
    message: str, diagnostic: Callable[[str], None] | None = None, *, error: bool = False
) -> None:
    """Send a structured event to the caller or the standard operation logger."""
    if diagnostic is not None:
        diagnostic(message)
    elif error:
        _LOGGER.warning(message)
    else:
        _LOGGER.info(message)


def extract_job_content(job_id: str, html: str) -> LinkedInJobContent:
    """Extract the parser2 source fields from already retrieved HTML."""
    soup = BeautifulSoup(html, "html.parser")
    title_element = soup.find(
        ["h1", "h2"], class_=re.compile(r"title", re.I)
    ) or soup.find(["h1", "h2"])
    flavors = [
        element.get_text(strip=True)
        for element in soup.find_all(
            ["a", "span"], class_=re.compile(r"topcard__org-name|topcard__flavor")
        )
        if element.get_text(strip=True)
    ]
    unique_flavors = list(dict.fromkeys(flavors))
    posted_element = soup.find(class_=re.compile(r"posted-time-ago", re.I))
    applicants_element = soup.find(class_=re.compile(r"num-applicants", re.I))
    criteria: dict[str, str] = {}
    for item in soup.find_all("li", class_=re.compile(r"job-criteria-item")):
        heading = item.find("h3")
        value = item.find("span")
        if heading and value:
            criteria[heading.get_text(strip=True)] = value.get_text(strip=True)

    description_element = soup.find(
        "div", class_=re.compile(r"show-more-less-html__markup|description__text")
    )
    description = None
    if description_element:
        for br in description_element.find_all("br"):
            br.replace_with("\n")
        for li in description_element.find_all("li"):
            li.insert_before("\n\u2022 ")
        description = description_element.get_text(separator="\n").strip()

    return LinkedInJobContent(
        job_id=job_id,
        title=title_element.get_text(strip=True) if title_element else None,
        company=unique_flavors[0] if unique_flavors else None,
        location=unique_flavors[1] if len(unique_flavors) > 1 else None,
        posted_time=posted_element.get_text(strip=True) if posted_element else None,
        applicants=applicants_element.get_text(strip=True) if applicants_element else None,
        criteria=criteria,
        about_the_job=description,
    )


def parse_job(
    job_id: str,
    store: JobStore,
    *,
    diagnostic: Callable[[str], None] | None = None,
) -> JobParseOutcome:
    """Parse one job from its already cached HTML without network access."""
    html = store.read_page(job_id)
    if html is None:
        raise FileStorageError(f"Cached page for job {job_id} is missing.")
    report_event(f"event=page_reused job_id={job_id}", diagnostic)
    try:
        content = extract_job_content(job_id, html)
    except (ValueError, TypeError) as error:
        return JobParseOutcome(job_id, error=f"extraction_{type(error).__name__}")
    if content.job_id != job_id:
        return JobParseOutcome(job_id, error="extracted_job_id_mismatch")
    if validate_job_content(content) != "OK":
        missing = [
            field for field in ("job_id", "title", "company", "about_the_job")
            if not getattr(content, field) or not getattr(content, field).strip()
        ]
        return JobParseOutcome(job_id, error=f"semantic_KO_missing_{','.join(missing)}")
    report_event(f"event=job_parsed job_id={job_id} status=OK", diagnostic)
    return JobParseOutcome(job_id, content=content)
