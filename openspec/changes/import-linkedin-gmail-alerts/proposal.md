# Proposal

## Why

LinkedIn job alerts arrive by email, making it tedious to collect vacancy links for later review. A repeatable local import can collect those links without losing processing progress or repeatedly adding the same vacancy.

## What Changes

- Add a local CLI utility that finds unprocessed Gmail messages from LinkedIn Job Alerts and extracts their complete LinkedIn job links.
- Save newly discovered jobs to a local Markdown checklist as unchecked entries, deduplicating by LinkedIn job ID while preserving existing entries and checkboxes.
- Label an email as processed only after all of its extracted jobs have been saved successfully.
- Authorize Gmail through an interactive Google OAuth flow on first use and reuse a locally stored, Git-ignored token for subsequent runs.
- Report authentication, extraction, storage, and labeling failures without silently marking failed messages as processed.

## Capabilities

### New Capabilities

- `linkedin-alert-import`: Import and deduplicate LinkedIn job-alert links from Gmail into a local checklist.

### Modified Capabilities

None.

## Non-goals

- Automatically processing or checking off vacancies, comparing CVs, or downloading full job descriptions.
- Deploying or scheduling a long-running service, or implementing an MCP server.
- Archiving or deleting Gmail messages.

## Impact

- Adds a separate backend CLI workflow, Gmail OAuth/API dependencies, local credential storage, and a local checklist.
- Requires Gmail account authorization and Google OAuth client configuration. Gmail read-and-modify access is a restricted scope.
- Leaves the existing single-CV, single-job-description comparison contract unchanged.
