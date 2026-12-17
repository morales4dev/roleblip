# LinkedIn job batch parser

[Backend setup and operation index](../README.md)

Turn imported checklist links into validated `JobDescription` records. Source
extraction preserves the parser2 spike's behavior; production code lives in
`roleblip.linkedin.job_parser` and `roleblip.linkedin.batch_processor`.

## Invocation

Use the backend uv environment. No model or Gmail credentials are needed: this
operation reads the importer checklist and fetches LinkedIn guest job pages.
The input file and the output's parent directory must already exist.

From `backend/`:

```bash
uv run --locked roleblip parse-jobs --input /path/to/alerts.md --output /path/to/jobs.json
uv run --locked roleblip parse-jobs --input /path/to/alerts.md --output /path/to/jobs.json --batch-size 10 --cache-dir /path/to/cache
```

`--input` and `--output` are required. `--batch-size` accepts integers 1-10 and
defaults to 10. See `roleblip parse-jobs --help`. This is a deliberately slow,
blocking operation; do not launch it expecting an immediate result.

Python scripts use the same operation:

```python
from pathlib import Path

from roleblip.linkedin import parse_jobs

result = parse_jobs(
    input_path=Path("/path/to/alerts.md"),
    output_path=Path("/path/to/jobs.json"),
    batch_size=10,
    cache_dir=Path("/path/to/cache"),
    diagnostic=print,
)
print(result.attempted, result.saved, result.failed, result.skipped, result.reconciled)
```

Omit `cache_dir` to use the repository-root default. Script callers handle
`ParseInputError`, `FileStorageError`, and `ChecklistStorageError` explicitly.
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
    }
  }
]
```

Pydantic checks field types and structure. The separate semantic validator returns
**OK** only when `job_id`, `title`, `company`, and `about_the_job` all contain
non-whitespace text. Otherwise it returns **KO**. Optional source text can be null;
criteria can be empty. No category, affinity, or other enrichment is generated.

OK results become `[x]` only after durable output storage. KO results become `[e]`
and retain their fetched HTML. A failure before semantic validation is also an
explicit job error, not a successful empty record.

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
cached HTML, and only then fetches LinkedIn. A saved record is reconciled to `[x]`
without fetching or parsing. Cached HTML can be processed locally without a fetch.

Fetched job-page HTML is durably written **before extraction** and retained after
extraction/semantic failure, including changed markup. Known HTTP error and login
responses are not accepted as job pages. Unknown HTTP-200 HTML may be retained as
raw investigation material; cache presence does not establish semantic success.
There is no automatic cache expiry or deletion.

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
reconciles `[x]` without extraction or HTTP. A crash before the first durable response
write can still require a fetch; one after extraction but before JSON commit can
require local extraction from cached HTML. Hardware failure, external deletion,
and competing writers are not covered by an absolute no-loss guarantee.

## Parser-owned pacing and HTTP failures

`roleblip.linkedin.job_parser.parse_job_batch(urls, store, diagnostic=...)` yields
individual outcomes from an ordered list of at most ten URLs. The outer processor
handles each outcome before asking for the next, so storage precedes further
requests. Merely importing these modules does not fetch jobs or sleep.

Between URLs in the same batch, the parser waits a fresh random **1-4 minutes**
(60-240 seconds), without shuffling or occasional extra breaks. There is no normal
per-URL pause after a batch's final URL.

On HTTP 429, the attempted job becomes `[e]`. After its state is saved, the parser
waits a fresh random **15-30 minutes** (900-1800 seconds), or longer if required by a
valid `Retry-After` delay/date, then proceeds without retrying it. An invalid header
is reported and the random cooldown is used. This cooldown also applies to the last
attempted job. Normal within/between-batch pauses remain separate and additive where
applicable. Other request/extraction/validation failures become reported `[e]`
outcomes; storage failures remain fatal.

Pacing does not guarantee that LinkedIn will allow access.

## Outer batches and stopping

The batch processor selects pending entries from the bottom and passes ordered URL
lists to the parser. Between batches it waits a fresh random **5-45 minutes**
(300-2700 seconds), with no normal pause after the final batch.

Each invocation attempts at most **100 jobs**, including failures and local
extraction from cached pages. Reconciliation of already saved records is not an
attempt. At the normal 100-attempt cap, all remaining pending entries from that
invocation become `[-]`. Existing failed/completed/skipped states stay untouched.
An interruption or storage failure does not mark unattempted jobs `[-]`.

With 100 attempts and the default ten batches, there are 90 per-URL pauses and nine
between-batch pauses: **135-765 minutes of normal waiting alone**, plus HTTP work
and any 429 cooldowns. The configured batch size changes the number of pauses,
not the fixed 100-attempt cap.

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
