# Tasks

## 1. OAuth setup

- [x] 1.1 Add the necessary Google OAuth and Gmail API dependencies and update the uv lockfile; verify `uv sync --locked` succeeds.
- [x] 1.2 Add ignored local paths for OAuth client configuration, token credentials, and the default checklist; verify them with `git check-ignore`.
- [x] 1.3 Implement local desktop OAuth and owner-only token persistence; verify offline tests cover first consent, token reuse, refresh failure, and file permissions.
- [x] 1.4 Document Google project setup, consent, credential files, seven-day testing limitations, and token safety; verify the documented steps match the implemented configuration.

## 2. Alert extraction and checklist

- [x] 2.1 Implement MIME and HTML/text extraction of complete direct LinkedIn job-view URLs and numeric IDs; verify offline tests cover multiple jobs, tracking parameters, entity decoding, repeated links, invalid hosts, and unsupported messages.
- [x] 2.2 Implement checklist reading and atomic updates with deduplication by job ID; verify offline tests cover new unchecked entries, preserved checked entries and original URLs, repeated IDs, malformed files, and write failures.
- [x] 2.3 Document checklist format, default path, and the requirement to avoid concurrent editing; verify the example matches the parser and output.

## 3. Gmail import and CLI

- [x] 3.1 Implement Gmail sender/label filtering, pagination, sender verification, and per-message labeling; verify mocked tests cover matching, already-labeled and unrelated messages, multiple pages, and Gmail errors.
- [x] 3.2 Implement save-before-label orchestration and explicit error reporting; verify mocked tests cover no extractable URLs, write failure, label failure followed by retry, and duplicate jobs across messages.
- [x] 3.3 Add the separate import CLI command and output option without changing comparison behavior; verify offline CLI tests cover success, failure, and the existing compare command.
- [x] 3.4 Document the command, label semantics, limitations, and manual operation; verify command help matches the runbook.

## 4. Integration verification

- [x] 4.1 Run the backend offline unit suite and `openspec validate import-linkedin-gmail-alerts --type change --strict`; verify both pass.
- [x] 4.2 With explicit user permission and sanitized representative alert data, optionally verify real Gmail extraction and retry behavior without exposing email contents; otherwise record that live verification was not performed.
  - Live Gmail verification was not performed; no explicit authorization or sanitized sample was provided.
