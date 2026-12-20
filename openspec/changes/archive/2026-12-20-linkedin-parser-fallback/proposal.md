# Proposal

## Why

LinkedIn job pages can use either an expanded-description markup or an older top-card markup. Retaining a parser for each structure avoids losing extraction coverage when LinkedIn serves either layout.

## What Changes

- Retain both extraction approaches as separate, versioned parser implementations: `ExpandableDescriptionJobParserV1` for expanded-description markup and `TopCardJobParserV1` for top-card markup.
- Try `ExpandableDescriptionJobParserV1` first and use `TopCardJobParserV1` only when the primary parser fails extraction or semantic validation.
- Never combine fields from different parser results.
- Record the identifier of the parser that produced each accepted `source_content` in a `metadata` object alongside `source_content`.
- Keep older saved records without metadata readable.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `linkedin-job-parsing`: Define ordered parser fallback, prohibit combining parser results, and persist the successful parser identifier as record metadata.

## Impact

- Affects LinkedIn job extraction, accepted job-record construction, and the parser runbook.
- Adds a metadata field to newly saved job records while preserving compatibility with existing records.
- No new dependencies or LinkedIn session-state detection are required.

## Non-goals

- Inferring or persisting whether the browser is signed in.
- Adding affinity scores or other CV-to-job comparison results.
- Changing capture, pacing, caching, batching, or checklist behavior.
