# LinkedIn job batch parser

[Backend setup and operation index](../README.md)

Turn imported checklist links into validated `JobDescription` records. Source
extraction tries `ExpandableDescriptionJobParserV1` first and uses
`TopCardJobParserV1` only if extraction or semantic validation fails. A saved
record uses the accepted result from exactly one parser; fields are never merged.
Production code lives in
`roleblip.linkedin.page_fetcher`, `roleblip.linkedin.job_parser`, and
`roleblip.linkedin.batch_processor`.

## Open the browser
google-chrome --remote-debugging-port=9222 --user-data-dir=/home/morales4dev/chromesink

## Invocation

Use the backend uv environment. No model or Gmail credentials are needed: this
operation reads the importer checklist and captures LinkedIn job pages with
Playwright and the installed Google Chrome browser.
The input file and the output's parent directory must already exist.

From `backend/`:

```bash
uv run --locked roleblip parse-jobs --input /path/to/alerts.md --output /path/to/jobs.json
uv run --locked roleblip parse-jobs --input /path/to/alerts.md --output /path/to/jobs.json --batch-size 10 --cache-dir /path/to/cache
uv run --locked roleblip parse-jobs --input /path/to/alerts.md --output /path/to/jobs.json --max-jobs-per-run 50 --url-delay-min-seconds 30 --url-delay-max-seconds 90
```

`--input` and `--output` are required. `--batch-size` accepts integers 1-10 and
defaults to 10. `--max-jobs-per-run` accepts positive integers and defaults to
100. Delay values are in seconds:

| CLI options | Defaults | Validation |
|---|---:|---|
| `--url-delay-min-seconds`, `--url-delay-max-seconds` | 60, 240 | Non-negative; minimum must not exceed maximum |
| `--batch-delay-min-seconds`, `--batch-delay-max-seconds` | 300, 2700 | Non-negative; minimum must not exceed maximum |
| `--rate-limit-delay-min-seconds`, `--rate-limit-delay-max-seconds` | 900, 1800 | Minimum must be positive and no greater than maximum |

Omit options to use these defaults. See `roleblip parse-jobs --help` for all
flags. This is a deliberately slow, blocking operation; do not launch it
expecting an immediate result.

Playwright is installed as a backend runtime dependency by `uv sync --locked`.
Google Chrome must be installed separately. Capture runs headed and reuses a
persistent profile at `./perfil_chrome_linkedin`, relative to the process working
directory. Git ignores this local session directory; do not commit or share it,
and do not run concurrent parser processes using the same profile.

Python scripts use the same operation:

```python
from pathlib import Path

from roleblip.linkedin import ParserSettings, parse_jobs

result = parse_jobs(
    input_path=Path("/path/to/alerts.md"),
    output_path=Path("/path/to/jobs.json"),
    settings=ParserSettings(
        batch_size=10,
        max_jobs_per_run=100,
        url_delay_min_seconds=60,
        url_delay_max_seconds=240,
        batch_delay_min_seconds=300,
        batch_delay_max_seconds=2700,
        rate_limit_delay_min_seconds=900,
        rate_limit_delay_max_seconds=1800,
    ),
    cache_dir=Path("/path/to/cache"),
    diagnostic=print,
)
print(result.attempted, result.saved, result.failed, result.skipped, result.reconciled)
```

Omit `cache_dir` to use the repository-root default. Script callers handle
`ParseInputError`, `PageCaptureError`, `FileStorageError`, and
`ChecklistStorageError` explicitly. Configure batch and pacing values in
`ParserSettings` and pass it as `settings`; `parse_jobs()` does not accept
individual tuning keywords.
The optional diagnostic callback receives structured events; without one, the
operation uses Python logging. Importing the package does not run the operation.

## Output and semantic acceptance

The output is one cumulative JSON array, not one file per run:

```json
[
  {
    "source_content": {
      "job_id": "123",
      "title": "Python Developer",
      "company": "Example",
      "location": null,
      "posted_time": null,
      "applicants": null,
      "criteria": {},
      "about_the_job": "Build APIs with Python."
    },
    "metadata": {
      "parser": "ExpandableDescriptionJobParserV1"
    }
  }
]
```

Pydantic checks field types and structure. The separate semantic validator returns
**OK** only when `job_id`, `title`, `company`, and `about_the_job` all contain
non-whitespace text. Otherwise it returns **KO**. Optional source text can be null;
criteria can be empty. `metadata.parser` records the identifier of the parser that
produced the accepted `source_content`; existing records without metadata remain
valid and are not assigned invented provenance. No category, affinity, or other
enrichment is generated.

OK results become `[x]` only after durable output storage. KO results become `[e]`
and retain their cached HTML. A capture or parsing failure is an explicit job
error, not a successful empty record.

## Checklist states

| State | Meaning | Attempted in a normal run |
|---|---|---|
| `[ ]` | Pending | Yes, bottom to top |
| `[x]` / `[X]` | Successful and saved | No |
| `[e]` | Failed | No |
| `[-]` | Deliberately skipped | No |

There are no retries of `[e]`, even when a cached page exists. `[-]` entries are
also excluded. The importer preserves every supported state and deduplicates
across them. Bottom-to-top means reverse file append order, not verified job
publication dates. URLs, notes, and existing newline styles are preserved.

## Cache and cumulative output

The default cache is `datasets/cache` **at the repository root**, regardless of
whether invocation starts in `backend/`. `--cache-dir` overrides the folder.
Explicit relative paths are interpreted from the calling directory.
Each cached page is `<job_id>.html`; the cache is separate from the checklist and
the final JSON. The default cache folder is Git-ignored; do not commit custom
cache/output locations containing private data.

For a pending job, the operation first checks the successful JSON records, then
cached HTML, and captures only cache misses. A saved record is reconciled to `[x]`
without capture or parsing. The fetcher receives all eligible URLs once, returns
ordered per-job outcomes, and the parser processes ready pages from disk only
after the capture phase has finished.

Each newly captured job-page HTML file is durably written **before the fetcher
continues to the next URL** and retained after extraction/semantic failure,
including changed markup. Known HTTP error and login responses are not accepted
as job pages. The final LinkedIn URL must identify the requested numeric job ID;
a redirect to a different or unrecognized job path is a capture failure and is
not cached. Cache presence does not establish semantic success. There is no
automatic cache expiry or deletion.

Each accepted job is added to the existing JSON array by job ID. Previous records
and any already stored additional fields remain unchanged. The complete accumulated
array is written to a temporary file, synchronized, and atomically replaces the
output; the committed output is never truncated in place or replaced by only the
latest batch. Only then is the checklist marked `[x]`.

## Recovery and operating limits

Run only one importer/parser writer at a time. Do not edit the checklist, output,
or cached pages during a run; concurrent modifications are not coordinated.

Storage failures stop processing immediately. Invalid/unreadable existing output
is not rebuilt from scratch. A checked job missing from the chosen output is an
inconsistency: locate the correct output rather than resetting its mark or refetching
it.

If interrupted after saving HTML, restarting a still-pending job uses that local
page. If interrupted after saving JSON but before updating the checklist, restarting
reconciles `[x]` without extraction or capture. A crash before the first durable
page write can still require a new capture; one after extraction but before JSON
commit can require local extraction from cached HTML. Hardware failure, external
deletion, and competing writers are not covered by an absolute no-loss guarantee.

## Capture pacing and HTTP failures

The batch processor calls the LinkedIn page fetcher once with all selected URLs.
The fetcher divides them into ordered batches of at most ten and captures cache
misses sequentially using one persistent Chrome context and one page. Cached pages
are reused without navigation. It returns one outcome per selected job; the
orchestrator verifies the complete ordered outcome-ID list before parsing or
committing any job. Only then does it call the single-job parser for ready pages.
Merely importing these modules does not launch a browser or sleep.

Normal pacing applies only to offers that need a network fetch. Within an original
offer batch, the fetcher waits a random **60-240 seconds** (default) between
network fetches. It waits a separate random **300-2700 seconds** (default) before
each network-active batch after the first, skipping cache-only batches. Cache hits
and cache-only runs add no normal pacing delays, and there is no normal pause after
the final network fetch. These ranges can be overridden with the corresponding
minimum/maximum CLI options or `ParserSettings` fields; normal ranges may be set to
zero to disable that wait.

On HTTP 429, the fetcher waits a random **900-1800 seconds** (default fallback),
or longer if required by a valid `Retry-After` delay/date, before continuing without
retrying that job in the same invocation. The fallback range is configurable, but
its minimum must remain positive. An invalid header is reported and the configured
random cooldown is used. After all capture outcomes return, the orchestrator marks
the rate-limited job `[e]`. Therefore, if the process is interrupted during that
cooldown, the checklist entry remains `[ ]` and can be attempted in a later run.
This cooldown also applies to the final rate-limited job. Rate-limit cooldowns and
normal pacing are separate and additive where both apply. Other
capture/extraction/validation failures become reported `[e]` outcomes; storage and
browser-startup failures stop the run.

Pacing does not guarantee that LinkedIn will allow access.

## Outer batches and stopping

The batch processor selects pending entries from the bottom up to
`max_jobs_per_run` and passes them to the fetcher once. The fetcher applies the
configured batch size and network-aware pacing internally. The parser is called
only after this capture phase returns.

Each invocation attempts at most the configured `max_jobs_per_run` jobs
(default **100**), including failures and local extraction from cached pages.
Reconciliation of already saved records is not an attempt. At the configured
attempt cap, all remaining pending entries from that invocation become `[-]`.
Existing failed/completed/skipped states stay untouched. An interruption or
storage failure does not mark unattempted jobs `[-]`.

With `max_jobs_per_run=100`, the default batch size, and every selected page fetched
from the network, there are 90 within-batch pauses and nine between-batch pauses:
**135-765 minutes of normal waiting alone**, plus browser navigation and any 429
cooldowns. Cache hits reduce the number of normal pauses. The configured batch size
and the number of network misses determine pacing; the job limit bounds total
attempts.

## Reports and exit status

The CLI prints a final summary and output path to standard output, and structured
stage/count/delay events to standard error. It does not print full tracked job URLs
or raw HTML. The output JSON itself contains the parsed job content.

- Status **0**: completed without attempted-job errors.
- Status **1**: completed with job errors, or stopped on a storage failure.
- Status **2**: input/configuration error (including invalid CLI arguments).

After a partial failure, use the existing checklist and output together; completed
records are retained, while `[e]` entries are excluded. When nothing is eligible,
no requests or normal sleeps occur. A new output is an empty JSON array until a
job is successfully saved; existing output is always retained.
