# Design

## Context

See `proposal.md` for motivation. `job_parser.py` currently exposes one extraction function and a `parse_job` operation that reads cached HTML, validates the extracted `LinkedInJobContent`, and returns a `JobParseOutcome`. `batch_processor.py` persists accepted content through `JobDescription`; the parser runbook documents the record shape and acceptance rules.

The existing `linkedin-job-parsing` spec delta defines ordered fallback, result isolation, parser provenance, and compatibility for saved records that predate metadata.

## Goals / Non-Goals

**Goals:**

- Keep layout-specific extraction implementations independent while retaining one public parse operation and one validation/persistence flow.
- Give each parser a versioned identity usable both in saved provenance and an explicit runtime registry.
- Keep parser provenance outside LinkedIn source content.
- Preserve existing saved records without rewriting them.

**Non-Goals:**

- Detect or persist browser authentication state.
- Add parser selection configuration or dynamically import classes from stored strings.
- Add affinity or other comparison metadata in this change.

## Decisions

### Separate extraction classes with versioned identifiers

The primary parser is the extraction implementation introduced by commit `30b67aa04c641dbc19c4858fcfaf8b43873ac029`, currently in `backend/src/roleblip/linkedin/job_parser.py`; it handles the expanded-description markup. The fallback parser is the extraction implementation from the parent of that commit, which handles the top-card/flavor markup. Name the primary `ExpandableDescriptionJobParserV1` and the fallback `TopCardJobParserV1`. Run the primary first and invoke the fallback only when primary extraction or semantic validation fails.

Represent these implementations as separate classes implementing the same narrow interface, such as `extract(job_id, html) -> LinkedInJobContent`. Their names identify parsing approaches, not LinkedIn session state.

Keep cached-page loading, semantic validation, outcomes, diagnostics, and storage in the existing shared `parse_job` flow. This avoids duplicating operational behavior between the extractors.

### Use an enum and explicit parser registry

Define a string enum whose values are the versioned parser class identifiers and an explicit registry mapping each identifier to its parser class. The registry instantiates only the supported classes; do not resolve persisted strings through arbitrary imports or reflection. Keep the primary and fallback order explicit: `ExpandableDescriptionJobParserV1` first, `TopCardJobParserV1` second.

Persist the enum's string value as `metadata.parser`. Preserve a registry alias if a Python class is renamed so existing saved identifiers remain resolvable.

### Accept one complete parser result

After each extractor runs, apply structural and semantic validation to that result. If it passes, stop and return that parser's content and identifier. If extraction raises a handled extraction error or semantic validation fails, try the next parser. Never fill missing fields from another parser's result. If neither result passes, return an explicit failure through the existing `JobParseOutcome` path so the batch processor retains its current failure behavior.

### Keep metadata adjacent to source content

Add a typed metadata object to `JobDescription`, as a sibling of `source_content`, with the parser identifier as its first field. The normal accepted-record path always supplies this metadata. Allow the field to be absent when validating older stored records; do not infer provenance for them or rewrite them. Add later process-derived values, such as affinity, to this metadata object in a separately scoped change.

### Test each layout and the fallback boundary

Use focused offline unit tests with captured or representative HTML fixtures for both the expanded-description and top-card markup. Verify primary success avoids fallback, extraction and semantic failures invoke fallback, both failures remain explicit, the selected parser identifier is saved, and source fields are never mixed. Verify existing records without metadata continue to load and preserve unrelated extra fields.

Update the parser runbook's output example and extraction description to document the fallback order, parser identifier, and sibling metadata shape.

## Risks / Trade-offs

- **A page may pass semantic validation with inaccurate extraction** → Preserve the current validation contract and add fixture-based assertions for each layout; fallback is triggered only by extraction or semantic failure, not by guessing which session state produced a page.
- **Renaming a parser class could orphan stored identifiers** → Treat enum values as persisted identifiers and retain registry aliases for identifiers already written.
- **Two extractors may both produce valid but different results** → The fixed primary-first policy accepts `ExpandableDescriptionJobParserV1`'s complete valid result and does not run or merge `TopCardJobParserV1`'s result.
- **Old records have no parser provenance** → Keep metadata optional during loading and leave historical records unchanged; only newly parsed records gain the field.

## Migration Plan

1. Add the parser enum, registry, separate extraction classes, and ordered fallback without changing capture or checklist processing.
2. Add optional typed metadata to `JobDescription` and supply the selected parser identifier for every newly accepted record.
3. Add offline parser and storage tests, then update the parser runbook.
4. Deploy without rewriting existing JSON or cached HTML. Roll back by restoring the prior parser code; existing records remain valid, and parser metadata is an additive sibling field.
