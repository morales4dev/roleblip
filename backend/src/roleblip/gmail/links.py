import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from html import unescape
from html.parser import HTMLParser
from typing import Literal
from urllib.parse import urlsplit

_URL_PATTERN = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_JOB_PATH_PATTERN = re.compile(r"^/comm/jobs/view/([0-9]+)/?$")
_TRAILING_TEXT_PUNCTUATION = ".,;:!?)]}"
_Rejection = Literal["invalid_url", "host", "authority", "path"]


@dataclass(frozen=True)
class LinkedInJobLink:
    """Represent a LinkedIn job's numeric ID and complete source URL."""

    job_id: str
    url: str


class _AnchorParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Collect anchor href attributes encountered while parsing HTML."""
        if tag.lower() != "a":
            return
        self.hrefs.extend(
            value for name, value in attrs if name.lower() == "href" and value
        )


def extract_job_links(
    raw_message: bytes, *, diagnostic: Callable[[str], None] | None = None
) -> list[LinkedInJobLink]:
    """Extract unique supported job links and optionally report parser counts."""
    message = BytesParser(policy=policy.default).parsebytes(raw_message)
    links: dict[str, LinkedInJobLink] = {}
    plain_parts = html_parts = candidate_count = accepted = 0
    rejected: Counter[_Rejection] = Counter()

    for part in message.walk():
        if part.get_content_disposition() == "attachment":
            continue
        content_type = part.get_content_type()
        if content_type not in {"text/plain", "text/html"}:
            continue

        content = part.get_content()
        if not isinstance(content, str):
            continue
        if content_type == "text/plain":
            plain_parts += 1
        else:
            html_parts += 1
        candidates = (
            _plain_text_urls(content)
            if content_type == "text/plain"
            else _html_link_targets(content)
        )
        for candidate in candidates:
            candidate_count += 1
            job_link, reason = _parse_linkedin_job_url(candidate)
            if job_link is not None:
                accepted += 1
                links.setdefault(job_link.job_id, job_link)
            elif reason is not None:
                rejected[reason] += 1

    if diagnostic is not None:
        diagnostic(
            f"event=parser_summary plain_parts={plain_parts} html_parts={html_parts} "
            f"candidates={candidate_count} accepted={accepted} unique_jobs={len(links)} "
            f"rejected_invalid_url={rejected['invalid_url']} "
            f"rejected_host={rejected['host']} rejected_authority={rejected['authority']} "
            f"rejected_path={rejected['path']}"
        )

    return list(links.values())


def _plain_text_urls(content: str) -> list[str]:
    return [
        unescape(match.group(0)).rstrip(_TRAILING_TEXT_PUNCTUATION)
        for match in _URL_PATTERN.finditer(content)
    ]


def _html_link_targets(content: str) -> list[str]:
    parser = _AnchorParser()
    parser.feed(content)
    parser.close()
    return parser.hrefs


def parse_linkedin_job_url(candidate: str) -> LinkedInJobLink | None:
    """Return a parsed link for a supported direct LinkedIn job URL, or None if unsupported."""
    link, _ = _parse_linkedin_job_url(candidate)
    return link


def _parse_linkedin_job_url(candidate: str) -> tuple[LinkedInJobLink | None, _Rejection | None]:
    try:
        parsed = urlsplit(candidate)
        port = parsed.port
    except ValueError:
        return None, "invalid_url"

    if parsed.scheme.lower() not in {"http", "https"}:
        return None, "invalid_url"
    if parsed.hostname not in {"linkedin.com", "www.linkedin.com"}:
        return None, "host"
    if parsed.username is not None or parsed.password is not None:
        return None, "authority"
    allowed_ports = {None, 443} if parsed.scheme.lower() == "https" else {None, 80}
    if port not in allowed_ports:
        return None, "authority"

    match = _JOB_PATH_PATTERN.fullmatch(parsed.path)
    if match is None:
        return None, "path"
    return LinkedInJobLink(job_id=match.group(1), url=candidate), None
