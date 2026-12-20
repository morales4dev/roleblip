# CV-to-job comparator

[Backend setup and operation index](../README.md)

Compare one CV with one job description and return one evidence-based Markdown
report. Each invocation is independent; no question or interaction history is kept.

## Prerequisites

Use the backend uv environment. Copy repository-root `.env.example` to `.env`,
set `MODEL_NAME` to a LiteLLM provider/model identifier, and set that provider's
API key, for example `OPENAI_API_KEY`. The `.env` file is Git-ignored.

## CLI

From `backend/`:

```bash
uv run --locked roleblip compare --cv /path/to/cv.txt --jd /path/to/job.md
```

Export the CV from Word as plain text (`.txt`). Copy only the job description text
from the page and save it as Markdown (`.md`). Saving a whole browser page generally
produces HTML, not Markdown. The CV and Markdown file must exist, contain
non-whitespace text, and use the expected extensions.

Alternatively, resolve a saved LinkedIn job by its ID:

```bash
uv run --locked roleblip compare --cv /path/to/cv.txt --job-id "4503003203"
```

By default, the CLI reads the repository-root `datasets/jobs.json`, regardless of
the current working directory. To use another jobs collection, pass its path:

```bash
uv run --locked roleblip compare --cv /path/to/cv.txt \
  --job-id "4503003203" --jobs-file /path/to/jobs.json
```

Use exactly one of `--jd` and `--job-id`; `--jobs-file` is only valid with
`--job-id`. The selected record's `source_content.about_the_job` is compared.
Unreadable or invalid JSON, a missing or duplicate matching ID, or an empty
description is reported as an input error (exit status 2), before a model request.

The Markdown report is printed to standard output; redirect it to a file if needed.
Use `roleblip compare --help` for flags.

## Python script

```python
import asyncio

from roleblip.comparison import compare_texts

report = asyncio.run(compare_texts(
    cv_text="Python, SQL, and data engineering experience.",
    jd_text="Required: Python and SQL.",
))
print(report)
```

Within an existing async application, `await compare_texts(...)` rather than starting
another event loop. This function accepts text strings, not paths or the batch
parser's JSON array. The CLI can resolve a stored job ID; Python callers that
start from a parser record still select it themselves and pass the text in
`record["source_content"]["about_the_job"]`. There is no automatic fetch/parse/
compare pipeline.

## Output, validation, and failures

The report groups required and preferred criteria with `match`, `partial_match`,
or `not_evidenced` assessments. Supported matches include exact evidence from the
supplied CV; lack of evidence does not establish that the candidate lacks a skill.
Structural response validation and separate evidence validation reject unreliable
model output.

CLI input errors exit with status 2. Provider configuration, request, response, or
evidence failures are reported as `ComparisonError` and exit with status 1. Script
callers should handle that exception explicitly. The current comparison uses one
direct LiteLLM request and does not retry failed model requests automatically.

## Privacy and cost

Each valid comparison sends the CV and job-description text to the configured model
provider and incurs input/output token usage according to its pricing. Review that
provider's privacy and retention terms first. RoleBlip does not log or persist the
raw inputs; the CLI prints the resulting report.
