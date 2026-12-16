# RoleBlip backend

Operator runbook for the Python agent core.

## Stack

Python 3.12-3.13. Dependencies and supported Python versions are declared in `pyproject.toml`, with exact resolutions in `uv.lock`. The local environment is `.venv`.

The importable async agent core and CLI live under `src/roleblip/`. Capability packages are separated into `comparison/` and `gmail/`; `cli.py` dispatches commands across them. Self-contained comparisons use one direct LiteLLM request. Requests that need model-directed tool actions use registered OpenAI Agents SDK `@function_tool`s in a bounded explicit Python loop, without the SDK Runner.

## Setup

The backend environment lives at `.venv` and is managed by uv. From this directory (`backend/`):

```bash
uv sync --locked
```

Copy `.env.example` to `.env` at the **repo root** (one directory above this file). Set `MODEL_NAME` to a LiteLLM provider/model identifier and set that provider's API key, such as `OPENAI_API_KEY`. `.env` is gitignored.

## Gmail OAuth setup

The LinkedIn alert importer uses the Gmail `gmail.modify` scope so it can read matching alerts and apply its processed label. It does not send, archive, or delete messages.

1. In Google Cloud, select or create a project and enable the Gmail API.
2. Configure the OAuth consent screen for the intended audience and add your account as a test user if the app is in external testing.
3. Create an OAuth client ID for a **Desktop app** and download its client configuration to `.gmail-client.json` in the repository root.
4. On the importer's first run, approve the requested Gmail access in the browser. The refresh credentials are saved to `.gmail-token.json` in the repository root and reused on later runs.

Both files are gitignored. The token file is written with owner-only permissions; this limits access by other local users but does not encrypt it or protect it from other processes running as your account. Do not share either file or commit them. If an external OAuth app remains in Testing, Gmail refresh tokens generally expire after seven days; Workspace policy, revocation, and other Google account changes can also require authorization again.

Imported jobs are saved in the repository-root `.linkedin-jobs.md` as entries such as:

```markdown
- [ ] <https://www.linkedin.com/jobs/view/1234567890?trackingId=example>
```

The importer deduplicates by numeric LinkedIn job ID and preserves existing URLs and checked states. Run one import at a time, and do not edit the checklist while an import is running; concurrent changes are not coordinated.

## Run

From this directory:

```bash
uv run --locked roleblip compare --cv /path/to/cv.txt --jd /path/to/job-description.md
```

Export your CV from Word as plain text (`.txt`). On the job page, select and copy only the job description, paste it into a text editor, and save it as Markdown (`.md`). Saving the whole browser page usually creates HTML, not Markdown.

The report is printed to standard output. Use `--help` for command options.

Each valid comparison makes one direct request to the configured LiteLLM provider.
The CV and job-description text are sent to that provider and use input/output tokens
according to its pricing. Review the provider's privacy and retention terms before
sending sensitive documents. RoleBlip does not log or persist the raw input contents;
the comparison report is printed to standard output.

To manually import LinkedIn job-alert links from Gmail:

```bash
uv run --locked roleblip import-linkedin-alerts
uv run --locked roleblip import-linkedin-alerts --output /path/to/jobs.md
uv run --locked roleblip import-linkedin-alerts --output /path/to/jobs.md --debug
```

The default output is the repository-root `.linkedin-jobs.md`; `--output` overrides it. Use `roleblip import-linkedin-alerts --help` for the available options. On first use, the command opens the OAuth consent flow described above. It searches individual messages from `jobalerts-noreply@linkedin.com` that do not have the `RoleBlip-Processed` label, creates that label if needed, and applies it only after the message's links are safely stored in the checklist. It does not send, archive, or delete mail, and it does not call a model. Messages with no supported direct job links remain unlabelled, are reported by message ID, and make the command exit nonzero. Run imports manually, one at a time; do not edit the checklist while one is running.

Use `--debug` to print structured progress events to standard error, including the current stage and cumulative counts of listed IDs, fetched messages, messages with supported links, newly saved jobs, labeled messages, and messages without supported links. On failure, the final diagnostic event shows the stage and counts reached so far. Diagnostic events omit message IDs, email contents, job URLs, and credentials; the existing error and warning messages can still contain message IDs or provider details, so review output before sharing it. This option does not change request pacing or retry quota failures.

For each parsed message, `event=parser_summary` reports examined plain-text and HTML parts, candidate URLs or HTML anchor targets, accepted candidates, and unique jobs. Rejection counts distinguish malformed URLs or unsupported schemes (`rejected_invalid_url`), unsupported hosts (`rejected_host`), disallowed credentials or ports (`rejected_authority`), and unsupported paths (`rejected_path`). A malformed or out-of-range port is counted as an invalid URL. Candidate and rejection counts do not include text that the parser does not recognize as a URL.

## Test

From this directory:

```bash
uv run --locked python -m pytest
```

Offline unit tests live in `tests/unit/` and mock model responses; they do not require provider credentials or network access. They cover configured provider routing, the one-shot English contract, clarification, unsupported and failure outcomes, internal tool iteration, and isolation across consecutive invocations. A live provider smoke test is optional and requires provider credentials.
