# Playwright URL capture

[Backend setup and operation index](../README.md)

The capture utility renders pages with Playwright and Chrome. A batch uses one
persistent browser context and one page, navigating URLs sequentially. LinkedIn
cache handling belongs to `roleblip.linkedin.page_fetcher`; this utility only
returns page-capture outcomes.

## Requirements and profile

Use the backend environment and install project dependencies with `uv sync
--locked`. The backend declares Playwright; Google Chrome must also be installed
because capture uses the `chrome` channel. The browser runs headed.

Playwright stores its persistent profile in `./perfil_chrome_linkedin`, relative
to the command's working directory. When run from inside the repository, Git
ignores this directory. It contains local browser session data; do not commit or
share it, and do not run simultaneous captures against the same profile.

## Capture one URL

From `backend/`:

```bash
uv run --locked python -m roleblip.util.capture_page https://example.com
uv run --locked python -m roleblip.util.capture_page https://example.com --output output/example.html
```

The default output is `capture.html` in the current directory. The utility
accepts absolute `http` and `https` URLs only.

## Capture a batch from Python

`capture_pages` yields one `PageCaptureOutcome` per URL while the shared browser
context remains open. Exhaust or explicitly close the iterator to release the
context:

```python
from roleblip.util.capture_page import capture_pages

for outcome in capture_pages(urls):
    if outcome.error is not None:
        # Handle this URL's capture failure.
        continue
    html = outcome.html
```

The utility does not cache pages or add LinkedIn pacing. The LinkedIn page
fetcher adds cache policy, per-job outcomes, and parser-specific pacing.
