# Design

## Context

The existing CLI compares two local files and does not access Gmail or retain comparison history. The import is a separate, explicitly invoked local workflow; see the proposal and `linkedin-alert-import` specification.

## Goals / Non-Goals

**Goals:**

- Make retries safe across local storage and Gmail label updates.
- Keep OAuth credentials and imported job data local, without involving a model.
- Preserve the original URL and any later manual checkbox changes.

**Non-Goals:**

- A continuously running process, remote deployment, mailbox-wide automation, or concurrent checklist editing.
- Inferring missing links or retrieving full vacancy descriptions.

## Decisions

### A separate direct Gmail API command

Add a dedicated `roleblip import-linkedin-alerts` CLI command rather than changing the comparison command. Use Google's Python OAuth and Gmail API libraries; no LLM or MCP server is needed for deterministic mailbox operations. Provide an output-path option with a repository-root `.linkedin-jobs.md` default, and ignore that default file in Git because job-search data is private.

### OAuth and local credentials

The operator enables the Gmail API, creates a Google OAuth desktop client, and stores its downloaded client configuration in a Git-ignored root dotfile such as `.gmail-client.json`. On first use, the command opens the browser for consent with the `gmail.modify` scope; subsequent runs load the locally saved refresh credentials from `.gmail-token.json` and refresh access when needed. Create the token file with owner-only permissions and never print tokens. If refresh fails, report it and require renewed authorization.

This refresh-token dotfile is an explicit, user-requested exception to the Python standard's environment-only secret-storage convention: OAuth refresh credentials are persisted and updated by the application, not placed in a tracked file. Git ignore prevents commits but is not encryption or protection against other processes running as the same user. The OAuth client configuration must also remain untracked.

For a personal account, Google's Personal OAuth audience can avoid the seven-day test-token expiry when available; external apps in Testing expire after seven days. Workspace administrative policy or revocation can still interrupt authorization. No automatic reauthorization is promised.

### Filter messages and extract URLs

Use Gmail's search query for the sender and absence of a dedicated `RoleBlip-Processed` label, paginate the complete result set before applying labels, and validate the sender address on each message. Apply labels to individual messages rather than entire threads. Ensure the label exists before processing.

Decode MIME text and HTML parts and inspect plain-text URLs and HTML link targets. Accept only HTTP(S) LinkedIn job-view links with a numeric job ID; HTML entity decoding recovers the actual URL without stripping its query string or other suffix. Avoid dereferencing links, executing email content, or treating message content as instructions. Deduplicate links across parts and messages by job ID.

An unrecognized email layout or a message with no supported links must be reported and remain unprocessed. The exact email format has not yet been verified against a real sample; tests should use sanitized representative fixtures.

### Checklist and retry ordering

Use Markdown entries of the form `- [ ] <full-url>`; angle-bracket autolinks keep ordinary URL punctuation intact. Read existing checked and unchecked entries, index their numeric job IDs, retain the original file content and checkbox states, and append only absent IDs. Fail explicitly on an unreadable or ambiguous checklist instead of replacing it.

For each message, first persist all new entries using a temporary file in the same directory and an atomic replacement, then add the Gmail label. If saving fails, do not label. If labeling fails or the process stops after saving, retrying sees the existing IDs and does not reset or duplicate them. This is retry-safe, not a distributed transaction. Do not run simultaneous imports or edit the checklist while importing; concurrent writers are outside this first version.

### Explicit operational failures

Report authentication, Gmail pagination/read/label, parsing, and local I/O errors; do not produce a success-shaped summary for failed work. An individual message with no extractable links remains untagged and is reported. Output counts and error context without raw email bodies or credentials.

## Risks / Trade-offs

- [Format drift or tracking redirects] -> Only supported direct job-view links are imported; unsupported layouts remain unprocessed for investigation rather than being silently marked complete.
- [Partial extraction] -> The parser cannot prove every vacancy was recognized without real samples. Validate representative sanitized alerts before relying on automation.
- [Broad Gmail permission] -> `gmail.modify` covers more than the filter; request consent explicitly and do not send or delete mail.
- [Local secrets and URLs] -> Ignore default local files in Git, restrict credential permissions, and document that local-user compromise can expose them.
- [Markdown edited concurrently] -> Run a single importer and avoid edits during a run; atomic replacement alone does not coordinate independent writers.

## Migration Plan

No existing comparison inputs or behavior require migration. After implementation, configure OAuth and run the importer manually; stop using the command to roll back. Existing local checklist and credentials remain under the user's control.
