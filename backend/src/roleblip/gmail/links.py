import re
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlsplit

_URL_PATTERN = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_JOB_PATH_PATTERN = re.compile(r"^/jobs/view/([0-9]+)/?$")
_TRAILING_TEXT_PUNCTUATION = ".,;:!?)]}"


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


def extract_job_links(raw_message: bytes) -> list[LinkedInJobLink]:
    """Parse a raw MIME email and return unique supported LinkedIn job links in first-seen order."""
    message = BytesParser(policy=policy.default).parsebytes(raw_message)
    links: dict[str, LinkedInJobLink] = {}

    for part in message.walk():
        if part.get_content_disposition() == "attachment":
            continue
        content_type = part.get_content_type()
        if content_type not in {"text/plain", "text/html"}:
            continue

        content = part.get_content()
        if not isinstance(content, str):
            continue
        candidates = (
            _plain_text_urls(content)
            if content_type == "text/plain"
            else _html_link_targets(content)
        )
        for candidate in candidates:
            job_link = parse_linkedin_job_url(candidate)
            if job_link is not None:
                links.setdefault(job_link.job_id, job_link)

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
    try:
        parsed = urlsplit(candidate)
        port = parsed.port
    except ValueError:
        return None

    if parsed.scheme.lower() not in {"http", "https"}:
        return None
    if parsed.hostname not in {"linkedin.com", "www.linkedin.com"}:
        return None
    if parsed.username is not None or parsed.password is not None:
        return None
    allowed_ports = {None, 443} if parsed.scheme.lower() == "https" else {None, 80}
    if port not in allowed_ports:
        return None

    match = _JOB_PATH_PATTERN.fullmatch(parsed.path)
    if match is None:
        return None
    return LinkedInJobLink(job_id=match.group(1), url=candidate)
