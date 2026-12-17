"""Capture rendered HTML from a URL with Playwright."""

import argparse
from pathlib import Path
from typing import Sequence
from urllib.parse import urlsplit


def capture_page(url: str) -> Path:
    """Open a URL in Chromium and save the rendered HTML."""
    parsed_url = urlsplit(url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise ValueError("URL must be an absolute http or https URL")

    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(url)
            html = page.content()
        finally:
            browser.close()

    return html


def save_page(url: str, output_path: Path) -> Path:
    """Open a URL in Chromium and save the rendered HTML."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    html = capture_page(url)
    output_path.write_text(html, encoding="utf-8")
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

    print(f"Saved rendered HTML to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
