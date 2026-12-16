# Proposal

## Why

When a Gmail import fails, the CLI does not show progress made before the error. This makes it difficult to distinguish a first-fetch quota failure from messages with no supported links.

## What Changes

- Add opt-in, privacy-conscious diagnostic output for import stages and counters, including partial progress on failure.
- Add parser diagnostics showing MIME-part and link-candidate counts, accepted links, and rejection categories.
- Identify the failing operation and quota retry attempts if retries occur, without logging email contents, job URLs, or credentials.
- Document how to enable and interpret the diagnostics.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `linkedin-alert-import`: Add opt-in import diagnostics and failure progress reporting.

## Impact

- Gmail import CLI and importer, their offline unit tests, and the backend runbook.
- No new dependencies or change to message selection, saving, labeling, or retry behavior.

## Non-goals

- Adding quota delays or retries.
- Saving email contents or changing how job links are extracted.
