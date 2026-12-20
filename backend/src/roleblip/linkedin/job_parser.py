"""Extract LinkedIn source content without import-time side effects."""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from bs4 import BeautifulSoup

from roleblip.files import FileStorageError
from roleblip.linkedin.models import LinkedInJobContent, ParserId, validate_job_content
from roleblip.linkedin.storage import JobStore

_LOGGER = logging.getLogger(__name__)

_ABOUT_HEADINGS = {"about the job", "acerca del empleo", "sobre el empleo"}
_APPLICANTS_RE = re.compile(r"\d+\+?\s+(applicants?|solicitantes|candidatos|solicitudes)", re.I)
_POSTED_RE = re.compile(r"\b(ago|hace)\b", re.I)

@dataclass(frozen=True)
class JobParseOutcome:
    """Represent parsed job content or an explicit extraction failure."""

    job_id: str
    content: LinkedInJobContent | None = None
    error: str | None = None
    parser_id: ParserId | None = None


def _description_from_box(box) -> str:
    lines = []
    for block in box.find_all(["p", "li"]):
        text = " ".join(block.get_text().split())
        if not text:
            continue
        lines.append(f"\u2022 {text}" if block.name == "li" else text)
    return "\n".join(lines)


class _JobContentParser(Protocol):
    def extract(self, job_id: str, html: str) -> LinkedInJobContent: ...


class ExpandableDescriptionJobParserV1:
    """Extract LinkedIn job content from expanded-description markup."""

    def extract(self, job_id: str, html: str) -> LinkedInJobContent:
        """Parse source fields from the expanded-description page structure."""
        return _extract_expandable_description_content(job_id, html)


class TopCardJobParserV1:
    """Extract LinkedIn job content from top-card markup."""

    def extract(self, job_id: str, html: str) -> LinkedInJobContent:
        """Parse source fields from the top-card page structure."""
        return _extract_top_card_content(job_id, html)


PARSER_REGISTRY: dict[ParserId, type[_JobContentParser]] = {
    ParserId.EXPANDABLE_DESCRIPTION_V1: ExpandableDescriptionJobParserV1,
    ParserId.TOP_CARD_V1: TopCardJobParserV1,
}
PARSER_ORDER = (
    ParserId.EXPANDABLE_DESCRIPTION_V1,
    ParserId.TOP_CARD_V1,
)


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


def _extract_expandable_description_content(job_id: str, html: str) -> LinkedInJobContent:
    soup = BeautifulSoup(html, "html.parser")

    # 1) Título y empresa: <title>"Título | Empresa | LinkedIn"
    title = company = None
    if soup.title and soup.title.string:
        parts = [p.strip() for p in soup.title.string.split("|")]
        if len(parts) >= 3:
            title, company = " | ".join(parts[:-2]), parts[-2]
        elif parts:
            title = parts[0]

    # Fallback de empresa: primer enlace a /company/ con texto
    if not company:
        for a in soup.select('a[href*="/company/"]'):
            text = a.get_text(strip=True)
            if text:
                company = text
                break

    # 2) Línea "ubicación · hace X · N applicants"
    location = posted = applicants = None
    strong = soup.find("strong", string=_APPLICANTS_RE)
    if strong and (line := strong.find_parent("p")):
        segments = [
            s.strip()
            for s in line.get_text("\x00", strip=True).split("\x00")
            if s.strip() and s.strip() != "\u00b7"
        ]
        for seg in segments:
            if _APPLICANTS_RE.search(seg):
                applicants = seg
            elif _POSTED_RE.search(seg):
                posted = seg
            elif location is None:
                location = seg

    # 3) Chips (Hybrid / Full-time...): enlaces con icono de check
    chips = []
    for svg in soup.find_all("svg", id="check-outline-small"):
        a = svg.find_parent("a")
        if a and (text := a.get_text(strip=True)):
            chips.append(text)
    criteria = {"Job preferences": ", ".join(dict.fromkeys(chips))} if chips else {}

    # 4) Descripción: caja expandible que sigue al h2 "About the job"
    description = None
    heading = next(
        (h for h in soup.find_all("h2") if h.get_text(strip=True).lower() in _ABOUT_HEADINGS),
        None,
    )
    if heading:
        box = heading.find_next(attrs={"data-testid": "expandable-text-box"})
        if box:
            description = _description_from_box(box) or None

    return LinkedInJobContent(
        job_id=job_id,
        title=title,
        company=company,
        location=location,
        posted_time=posted,
        applicants=applicants,
        criteria=criteria,
        about_the_job=description,
    )


def _extract_top_card_content(job_id: str, html: str) -> LinkedInJobContent:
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


def extract_job_content(job_id: str, html: str) -> LinkedInJobContent:
    """Extract content with the primary expanded-description parser."""
    return ExpandableDescriptionJobParserV1().extract(job_id, html)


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
    last_error = "no_parser_accepted_content"
    for parser_id in PARSER_ORDER:
        parser = PARSER_REGISTRY[parser_id]()
        try:
            content = parser.extract(job_id, html)
        except (ValueError, TypeError) as error:
            last_error = f"extraction_{type(error).__name__}"
            report_event(
                f"event=parser_attempt job_id={job_id} parser_id={parser_id}"
                f" status=KO reason={last_error}",
                diagnostic,
                error=True,
            )
            continue
        if content.job_id != job_id:
            last_error = "extracted_job_id_mismatch"
        elif validate_job_content(content) != "OK":
            missing = [
                field for field in ("job_id", "title", "company", "about_the_job")
                if not getattr(content, field) or not getattr(content, field).strip()
            ]
            last_error = f"semantic_KO_missing_{','.join(missing)}"
        else:
            report_event(
                f"event=job_parsed job_id={job_id} status=OK parser_id={parser_id}",
                diagnostic,
            )
            return JobParseOutcome(job_id, content=content, parser_id=parser_id)
        report_event(
            f"event=parser_attempt job_id={job_id} parser_id={parser_id}"
            f" status=KO reason={last_error}",
            diagnostic,
            error=True,
        )
    return JobParseOutcome(job_id, error=last_error)
