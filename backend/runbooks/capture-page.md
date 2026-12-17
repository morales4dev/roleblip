# Playwright URL capture spike

This standalone script opens a URL in headless Chromium and saves the rendered
page HTML. It is not part of the RoleBlip project.

## Requirements
playwright>=1.50,<2

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
```

## Run

```bash
python capture_page.py https://example.com
python capture_page.py https://example.com --output output/example.html
```

The default output is `capture.html` in the current directory. Existing output
files are overwritten. The script accepts absolute `http` and `https` URLs only.
