# LinkedIn alert importer

[Backend setup and operation index](../README.md)

Import LinkedIn job links from Gmail into a local Markdown checklist. This operation
does not fetch job descriptions or call a model.

## Prerequisites and authorization

Use the uv-managed environment described in the backend README. The importer uses
the Gmail `gmail.modify` scope to read matching alerts and apply its processed label.
It does not send, archive, or delete messages.

1. Select or create a Google Cloud project and enable the Gmail API.
2. Configure the OAuth consent screen and add your account as a test user if external
   testing requires it.
3. Create a **Desktop app** OAuth client and download its configuration to
   `.gmail-client.json` in the repository root.
4. On first invocation, approve the browser consent flow. Credentials are saved to
   the repository-root `.gmail-token.json` and reused subsequently.

Both files are Git-ignored. The token file has owner-only permissions, not encryption
or protection from other processes running as your account. Do not share or commit
either file. External apps in Testing generally have refresh tokens expiring after
seven days; Workspace policy, revocation, and account changes can also require consent
again.

## CLI

From `backend/`:

```bash
uv run --locked roleblip import-linkedin-alerts
uv run --locked roleblip import-linkedin-alerts --output /path/to/alerts.md
uv run --locked roleblip import-linkedin-alerts --output /path/to/alerts.md --debug
```

Default output: repository-root `.linkedin-jobs.md`. Explicit relative paths are
relative to the calling directory. See `roleblip import-linkedin-alerts --help`.

The importer selects individual messages from `jobalerts-noreply@linkedin.com`
without the `RoleBlip-Processed` label. It creates the label if needed and applies
it only after every extracted job is already present or safely saved.

## Python script

Run scripts in the backend environment:

```python
from pathlib import Path

from roleblip.gmail.auth import get_gmail_credentials
from roleblip.gmail.importer import build_gmail_service, import_linkedin_alerts

credentials = get_gmail_credentials()
service = build_gmail_service(credentials)
result = import_linkedin_alerts(service, Path("/path/to/alerts.md"))
print(result.added_jobs, result.unprocessed_message_ids)
```

Handle `GmailAuthorizationError` and `GmailImportError` explicitly in callers.
Scripts can pass a `diagnostic` callback to `import_linkedin_alerts` to consume
the same structured diagnostic events as the CLI's debug option.

## Output and safe operation

```markdown
- [ ] <https://www.linkedin.com/comm/jobs/view/1234567890?trackingId=example>
```

The importer retains complete URLs and deduplicates by numeric job ID, preserving
existing URLs and checkbox states. Newly discovered jobs are appended at the bottom.
The parser also uses `[e]` for failed jobs and `[-]` for deliberately skipped jobs;
the importer preserves these marks and deduplicates their IDs without making them
pending again. Existing `[x]` and `[X]` marks remain supported.
Run only one importer/parser writer at a time; do not edit the checklist while a
writer is running. Concurrent changes are not coordinated.

## Failures and diagnostics

Authentication, fetching, storage, and labeling failures are reported and make the
CLI exit nonzero. Messages without supported direct job links remain unlabelled,
are reported by message ID, and also produce a nonzero exit. If labeling fails after
saving, a later import deduplicates the saved jobs without resetting their states.

`--debug` prints structured progress to standard error: stage, listed message IDs,
fetched messages, messages with supported links, newly saved jobs, and labeled
messages. The final diagnostic event on failure includes the stage and counts
reached. Messages without supported links have their own outcome.

`event=parser_summary` reports examined plain-text and HTML parts, candidate URLs or
anchor targets, accepted candidates, and unique jobs. Rejections are classified as
`rejected_invalid_url`, `rejected_host`, `rejected_authority`, or `rejected_path`.
Malformed or out-of-range ports count as invalid URLs. Counts exclude text that is
not recognized as a URL.

Diagnostic events omit message IDs, raw email contents, URLs, and credentials.
Existing error/warning messages can still contain message IDs or provider details;
review output before sharing. Debug mode changes neither request pacing nor retry
behavior. Email contents, extracted links, and credentials are not sent to a model.
