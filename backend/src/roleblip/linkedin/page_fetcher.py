"""Resolve cached LinkedIn pages and capture cache misses in one browser session."""

import math
import random
import re
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import Literal, TypeAlias
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from roleblip.gmail.links import LinkedInJobLink
from roleblip.linkedin import job_parser
from roleblip.linkedin.settings import ParserSettings
from roleblip.linkedin.storage import JobStore
from roleblip.util.capture_page import PageCaptureOutcome, capture_pages

_FINAL_JOB_PATH_PATTERN = re.compile(r"^(?:/comm)?/jobs/view/([0-9]+)(?:/|$)")


@dataclass(frozen=True)
class PageReady:
    """Represent a page available for parsing from cache or capture."""

    job_id: str
    source: Literal["cache", "network"]


@dataclass(frozen=True)
class PageFetchFailure:
    """Represent a page that could not be captured for a job."""

    job_id: str
    reason: str


@dataclass(frozen=True)
class PageRateLimited:
    """Represent a rate-limited job and its server-requested cooldown."""

    job_id: str
    retry_after_seconds: float


PageFetchOutcome: TypeAlias = PageReady | PageFetchFailure | PageRateLimited


def _retry_after_seconds(
    value: str | None, diagnostic: Callable[[str], None] | None
) -> float:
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
        job_parser.report_event(
            "event=retry_after_invalid policy=random_cooldown", diagnostic, error=True
        )
        return 0.0


def _header(headers: dict[str, str], name: str) -> str | None:
    return next((value for key, value in headers.items() if key.lower() == name), None)


class LinkedInPageFetcher:
    """Resolve and capture a run's pages, caching each success before continuing."""

    def __init__(
        self,
        store: JobStore,
        *,
        settings: ParserSettings | None = None,
        diagnostic: Callable[[str], None] | None = None,
    ) -> None:
        self._store = store
        self._settings = settings if settings is not None else ParserSettings()
        self._diagnostic = diagnostic

    def fetch(self, links: Sequence[LinkedInJobLink]) -> list[PageFetchOutcome]:
        """Return one ordered capture outcome for every submitted job."""
        self._validate_links(links)
        cached_ids = {
            link.job_id for link in links if self._store.read_page(link.job_id) is not None
        }
        missing_links = [link for link in links if link.job_id not in cached_ids]
        captures = (
            capture_pages([link.url for link in missing_links])
            if missing_links
            else None
        )
        capture_iterator = iter(captures) if captures is not None else None
        outcomes: list[PageFetchOutcome] = []
        previous_network_batch = False

        try:
            for batch_start in range(0, len(links), self._settings.batch_size):
                batch = links[
                    batch_start : batch_start + self._settings.batch_size
                ]
                batch_number = batch_start // self._settings.batch_size + 1
                has_network_misses = any(
                    link.job_id not in cached_ids for link in batch
                )
                if has_network_misses and previous_network_batch:
                    self._cool_down(
                        "between_batches",
                        random.uniform(
                            self._settings.batch_delay_min_seconds,
                            self._settings.batch_delay_max_seconds,
                        ),
                    )
                job_parser.report_event(
                    f"event=batch_started batch={batch_number} jobs={len(batch)}",
                    self._diagnostic,
                )
                outcomes.extend(self._fetch_batch(batch, cached_ids, capture_iterator))
                job_parser.report_event(
                    f"event=batch_complete batch={batch_number}", self._diagnostic
                )
                if has_network_misses:
                    previous_network_batch = True
        finally:
            if captures is not None:
                captures.close()

        return outcomes

    def _validate_links(self, links: Sequence[LinkedInJobLink]) -> None:
        job_ids = [link.job_id for link in links]
        if len(job_ids) != len(set(job_ids)):
            raise ValueError("A capture operation cannot contain duplicate job IDs.")
        saved_ids = self._store.saved_ids
        if any(job_id in saved_ids for job_id in job_ids):
            raise ValueError("Saved jobs must not be submitted for page capture.")

    def _fetch_batch(
        self,
        batch: Sequence[LinkedInJobLink],
        cached_ids: set[str],
        capture_iterator: Iterator[PageCaptureOutcome] | None,
    ) -> list[PageFetchOutcome]:
        outcomes: list[PageFetchOutcome] = []
        remaining_network_fetches = sum(
            link.job_id not in cached_ids for link in batch
        )
        for link in batch:
            is_network_fetch = link.job_id not in cached_ids
            outcome = self._fetch_one(link, cached_ids, capture_iterator)
            outcomes.append(outcome)
            self._report_outcome(outcome)

            if isinstance(outcome, PageRateLimited):
                delay = max(
                    random.uniform(
                        self._settings.rate_limit_delay_min_seconds,
                        self._settings.rate_limit_delay_max_seconds,
                    ),
                    outcome.retry_after_seconds,
                )
                self._cool_down("rate_limit", delay)
            if is_network_fetch:
                remaining_network_fetches -= 1
                if remaining_network_fetches:
                    self._cool_down(
                        "between_urls",
                        random.uniform(
                            self._settings.url_delay_min_seconds,
                            self._settings.url_delay_max_seconds,
                        ),
                    )
        return outcomes

    def _fetch_one(
        self,
        link: LinkedInJobLink,
        cached_ids: set[str],
        capture_iterator: Iterator[PageCaptureOutcome] | None,
    ) -> PageFetchOutcome:
        if link.job_id in cached_ids:
            job_parser.report_event(
                f"event=page_reused job_id={link.job_id}", self._diagnostic
            )
            return PageReady(job_id=link.job_id, source="cache")

        if capture_iterator is None:
            raise RuntimeError("Capture iterator missing for an uncached page.")
        capture = next(capture_iterator)
        if capture.url != link.url:
            raise RuntimeError("Capture results did not preserve URL order.")

        outcome = self._classify_capture(link, capture)
        if isinstance(outcome, PageReady):
            if capture.html is None:
                raise RuntimeError("Successful capture returned no HTML.")
            self._store.save_page(link.job_id, capture.html)
            job_parser.report_event(
                f"event=page_cached job_id={link.job_id}", self._diagnostic
            )
        return outcome

    def _classify_capture(
        self, link: LinkedInJobLink, capture: PageCaptureOutcome
    ) -> PageFetchOutcome:
        if capture.status_code == 429:
            return PageRateLimited(
                job_id=link.job_id,
                retry_after_seconds=_retry_after_seconds(
                    _header(dict(capture.headers), "retry-after"), self._diagnostic
                ),
            )
        if capture.status_code != 200:
            reason = (
                f"http_status_{capture.status_code}"
                if capture.status_code is not None
                else capture.error or "missing_response"
            )
            return PageFetchFailure(job_id=link.job_id, reason=reason)

        try:
            final_url = urlsplit(capture.final_url or "")
        except ValueError:
            return PageFetchFailure(
                job_id=link.job_id, reason="unexpected_response_destination"
            )
        blocked_paths = ("/login", "/uas/login", "/checkpoint", "/authwall")
        if final_url.hostname not in {"linkedin.com", "www.linkedin.com"} or any(
            final_url.path.startswith(path) for path in blocked_paths
        ):
            return PageFetchFailure(
                job_id=link.job_id, reason="unexpected_response_destination"
            )
        final_job = _FINAL_JOB_PATH_PATTERN.match(final_url.path)
        if final_job is None or final_job.group(1) != link.job_id:
            return PageFetchFailure(job_id=link.job_id, reason="job_id_mismatch")
        if capture.error is not None:
            return PageFetchFailure(
                job_id=link.job_id, reason=f"capture_{capture.error}"
            )
        if capture.html is None:
            return PageFetchFailure(job_id=link.job_id, reason="capture_empty_html")
        if BeautifulSoup(capture.html, "html.parser").find(
            "input", attrs={"type": "password"}
        ) is not None:
            return PageFetchFailure(job_id=link.job_id, reason="login_response")
        return PageReady(job_id=link.job_id, source="network")

    def _report_outcome(self, outcome: PageFetchOutcome) -> None:
        if isinstance(outcome, PageReady):
            reason = None
        elif isinstance(outcome, PageRateLimited):
            reason = "http_429"
        else:
            reason = outcome.reason
        job_parser.report_event(
            f"event=page_capture job_id={outcome.job_id} "
            f"status={'KO' if reason else 'OK'}"
            + (f" reason={reason}" if reason else ""),
            self._diagnostic,
            error=reason is not None,
        )

    def _cool_down(self, kind: str, delay: float) -> None:
        job_parser.report_event(
            f"event=cooldown kind={kind} seconds={delay:.3f}", self._diagnostic
        )
        time.sleep(delay)
