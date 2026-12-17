"""Extract LinkedIn source content without import-time side effects."""

import logging
import math
import random
import re
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup

from roleblip.gmail.links import LinkedInJobLink, parse_linkedin_job_url
from roleblip.linkedin.models import LinkedInJobContent, validate_job_content
from roleblip.linkedin.storage import JobStore
from roleblip.util.capture_page import capture_page

_LOGGER = logging.getLogger(__name__)
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        " (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
}


@dataclass(frozen=True)
class JobParseOutcome:
    """Yield accepted content or an explicit failure before processing another URL."""

    job_id: str
    content: LinkedInJobContent | None = None
    error: str | None = None
    rate_limited: bool = False
    retry_after_seconds: float = 0.0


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


def _retry_after_seconds(value: str | None, diagnostic: Callable[[str], None] | None) -> float:
    if value is None:
        return 0.0
    try:
        if re.fullmatch(r"[0-9]+", value.strip()):
            delay = float(value)
        else:
            deadline = parsedate_to_datetime(value)
            if deadline.tzinfo is None:
                raise ValueError("HTTP date has no timezone.")
            delay = max(0.0, deadline.timestamp() - time.time())
        if not math.isfinite(delay):
            raise ValueError("Non-finite retry deadline.")
        return delay
    except (ValueError, TypeError, OverflowError):
        report_event("event=retry_after_invalid policy=random_cooldown", diagnostic, error=True)
        return 0.0


def _parse_one(
    link: LinkedInJobLink, store: JobStore, diagnostic: Callable[[str], None] | None
) -> JobParseOutcome:
    job_id = link.job_id
    job_description_url = f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"
    html = store.read_page(job_id)
    if html is None:
        # try:

        #     response = requests.get(
        #         job_description_url,
        #         headers=_HEADERS,
        #         timeout=15,
        #     )
        #     if response.status_code == 429:
        #         return JobParseOutcome(
        #             job_id, error="http_429", rate_limited=True,
        #             retry_after_seconds=_retry_after_seconds(response.headers.get("Retry-After"), diagnostic),
        #         )
        #     response.raise_for_status()
        # except requests.RequestException as error:
        #     return JobParseOutcome(job_id, error=f"request_{type(error).__name__}")

        # final_url = urlsplit(response.url)
        # blocked_paths = ("/login", "/uas/login", "/checkpoint", "/authwall")
        # if final_url.hostname not in {"linkedin.com", "www.linkedin.com"} or any(
        #     final_url.path.startswith(path) for path in blocked_paths
        # ):
        #     return JobParseOutcome(job_id, error="unexpected_response_destination")
        # html = response.text
        html = capture_page(job_description_url)

        if BeautifulSoup(html, "html.parser").find("input", attrs={"type": "password"}) is not None:
            return JobParseOutcome(job_id, error="login_response")
        store.save_page(job_id, html)
        report_event(f"event=page_cached job_id={job_id}", diagnostic)
    else:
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
    return JobParseOutcome(job_id, content=content)


def parse_job_batch(
    urls: Sequence[str], store: JobStore, *, diagnostic: Callable[[str], None] | None = None
) -> Iterator[JobParseOutcome]:
    """Process up to ten ordered URLs, yielding before cooldowns or further requests."""
    if len(urls) > 10:
        raise ValueError("A parser batch cannot contain more than ten URLs.")
    links: list[LinkedInJobLink] = []
    for url in urls:
        link = parse_linkedin_job_url(url)
        if link is None:
            raise ValueError("Batch contains an unsupported LinkedIn job URL.")
        if link.job_id not in store.saved_ids:
            links.append(link)
        else:
            report_event(f"event=job_reused job_id={link.job_id}", diagnostic)
    for index, link in enumerate(links):
        outcome = _parse_one(link, store, diagnostic)
        report_event(
            f"event=job_parsed job_id={link.job_id} status={'KO' if outcome.error else 'OK'}"
            + (f" reason={outcome.error}" if outcome.error else ""),
            diagnostic, error=outcome.error is not None,
        )
        yield outcome
        if outcome.rate_limited:
            delay = max(random.uniform(900, 1800), outcome.retry_after_seconds)
            report_event(f"event=cooldown kind=rate_limit seconds={delay:.3f}", diagnostic)
            time.sleep(delay)
        if index + 1 < len(links):
            delay = random.uniform(60, 240)
            report_event(f"event=cooldown kind=between_urls seconds={delay:.3f}", diagnostic)
            time.sleep(delay)
