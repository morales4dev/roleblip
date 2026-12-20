"""Capture rendered HTML from one or more URLs with Playwright."""

import argparse
import sys
from collections.abc import Generator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit


@dataclass(frozen=True)
class PageCaptureOutcome:
    """Represent one captured page or one page-level capture failure."""

    url: str
    html: str | None = None
    status_code: int | None = None
    final_url: str | None = None
    headers: Mapping[str, str] = field(default_factory=dict)
    error: str | None = None


class PageCaptureError(RuntimeError):
    """Report a failed single-page capture requested by the standalone command."""


def _validate_url(url: str) -> None:
    parsed_url = urlsplit(url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise ValueError("URL must be an absolute http or https URL")

def capture_pages(urls: Sequence[str]) -> Generator[PageCaptureOutcome, None, None]:
    """Yield sequential page outcomes while reusing one persistent Chrome context."""
    for url in urls:
        _validate_url(url)
    if not urls:
        return

    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        try:
            # 1a. Open your real Chrome with a persistent profile (only once for the entire script)
            # context = playwright.chromium.launch_persistent_context(
            #     user_data_dir="./perfil_chrome_linkedin",
            #     channel="chrome", # Use your installed Google Chrome
            #     headless=False, # avoid detection of headless environment
            #     args=["--disable-blink-features=AutomationControlled"],
            # )

            # 1b. We connect to your already open browser instead of launching a new one
            browser = playwright.chromium.connect_over_cdp("http://localhost:9222")
            # We use your context and current window
            context = browser.contexts[0]

        except PlaywrightError as error:
            raise PageCaptureError("Could not start the persistent Chrome context.") from error
        try:
            page = context.pages[0] if context.pages else context.new_page()
            for url in urls:
                response = None
                try:
                    response = page.goto(url, wait_until="domcontentloaded")
                    status_code = response.status if response is not None else None
                    final_url = page.url
                    headers = dict(response.headers) if response is not None else {}
                    if status_code != 200:
                        yield PageCaptureOutcome(
                            url=url,
                            status_code=status_code,
                            final_url=final_url,
                            headers=headers,
                            error="http_status" if status_code is not None else "missing_response",
                        )
                        continue
                    # Wait for the job title to appear, indicating that the page has fully loaded
                    # page.wait_for_selector("h2.top-card-layout__title", timeout=15000)
                    # wait fpr the main container <main> to load
                    page.wait_for_selector("main", timeout=15000)
                    # short sleep to ensure the description finishes rendering
                    page.wait_for_timeout(4000)
                    yield PageCaptureOutcome(
                        url=url,
                        html=page.content(),
                        status_code=status_code,
                        final_url=final_url,
                        headers=headers,
                    )
                except PlaywrightTimeoutError:
                    yield PageCaptureOutcome(
                        url=url,
                        status_code=response.status if response is not None else None,
                        final_url=page.url,
                        headers=dict(response.headers) if response is not None else {},
                        error="playwright_timeout",
                    )
                except PlaywrightError:
                    yield PageCaptureOutcome(
                        url=url,
                        status_code=response.status if response is not None else None,
                        final_url=page.url,
                        headers=dict(response.headers) if response is not None else {},
                        error="playwright_error",
                    )
        finally:
            context.close()


def capture_page(url: str, output_path: Path) -> Path:
    """Capture one rendered page and save it to the requested output path."""
    _validate_url(url)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with closing(capture_pages((url,))) as outcomes:
        outcome = next(outcomes)
    if outcome.error is not None or outcome.html is None:
        raise PageCaptureError(f"Could not capture page ({outcome.error or 'empty_html'}).")
    output_path.write_text(outcome.html, encoding="utf-8")
    return output_path


def main(argv: Sequence[str] | None = None) -> int:
    """Run the URL capture command."""
    parser = argparse.ArgumentParser(description="Save rendered HTML from a web page")
    parser.add_argument("url", help="Absolute http or https URL to open")
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=Path("capture.html"),
        help="HTML output file (default: capture.html)",
    )
    args = parser.parse_args(argv)

    try:
        output_path = capture_page(args.url, args.output)
    except ValueError as error:
        parser.error(str(error))
    except PageCaptureError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(f"Saved rendered HTML to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
