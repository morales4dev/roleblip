# Design

## Context

The importer lists all message IDs before fetching messages one at a time. It saves each message's jobs before labeling it. The CLI currently prints aggregate results only after a successful return.

## Goals / Non-Goals

**Goals:** Make the progress preceding an error observable without disclosing mailbox content or changing normal output.

**Non-Goals:** Change Gmail request pacing, retries, link parsing, or persistence semantics.

## Decisions

- Add an import-specific `--debug` switch and write diagnostic events to stderr. Default invocations retain their current output. This avoids making high-volume diagnostics mandatory.
- Pass an optional diagnostic sink into the importer. Emit stage transitions and cumulative counters as work completes, including list-page progress and the save and label outcomes for each message. Report counters again on failures before propagating the existing error. This avoids losing progress when the result object is never returned.
- Use ordinal positions and aggregate counts, not message IDs, addresses, message bodies, URLs, credentials, or raw provider responses, in diagnostic events. Existing error messages remain unchanged. The importer currently has no quota retries; if retry logic is added separately, its attempts can be traced there.
- Extend the existing optional diagnostic sink into link extraction. For each message, report counts of examined plain-text and HTML parts, candidate links, accepted candidates, unique job IDs, and rejected candidates grouped by fixed categories: malformed or unsupported scheme, unsupported host, invalid authority or port, and unsupported path. The parser must classify the same validation checks it already applies rather than maintain a second, divergent URL validator.
- Keep atomic checklist writes and the save-before-label order unchanged. A failure during labeling must show saved jobs separately from successful labels.

## Risks / Trade-offs

- [Diagnostics can be verbose] -> Enable them only when requested.
- [Errors may occur while listing pages] -> Track listed IDs incrementally, before individual messages are fetched.
- [Exceptions might contain private content] -> Do not include exception text in diagnostic events; preserve the existing error reporting path.

## Migration Plan

The new switch is optional and requires no data migration. Remove the switch and its instrumentation to roll back.
