# Proposal

## Why

The Gmail importer already saves deduplicated LinkedIn job links, but there is no integrated process that turns that checklist into typed job records. The user reports that the single-job extraction spike works well; the next step is bounded, paced batch processing with durable progress so expensive successful work is not fetched again.

## What Changes

- Add a batch-processing CLI with `--input` for the importer's Markdown checklist and `--output` for a JSON array. `parse-jobs` is the agreed working command name.
- Represent each array entry as a Pydantic `JobDescription` containing `source_content`, typed as `LinkedInJobContent`. Preserve the extracted fields: `job_id`, `title`, `company`, `location`, `posted_time`, `applicants`, `criteria`, and `about_the_job`. Do not add speculative analysis fields.
- Run a separate semantic validator after extraction and structural/type validation. It returns OK only when `job_id`, `title`, `company`, and `about_the_job` each contain non-whitespace text; otherwise it returns KO. Save and mark `[x]` only for OK; mark `[e]` for KO while preserving cached HTML. This intentionally rejects incomplete records that the extraction spike can return.
- Process only unchecked `[ ]` entries, starting at the bottom of the file, preserving that order without shuffling. This means reverse append order, not verified publication-date order.
- Give the parser a list of URLs per batch. Make batch size configurable, defaulting to 10. Process URLs sequentially inside each batch, preserving the extraction approach and endpoint from `parser2.py`, rather than adopting `parser3.py` unchanged.
- Apply random pauses of 1-4 minutes between URLs, without the spike's occasional extra breaks. The outer batch processor applies a separate random 5-45-minute pause between batches, only when another batch remains.
- On HTTP 429, mark the attempted job `[e]`, preserve saved work, wait a random 15-30 minutes or longer when required by `Retry-After`, and continue with the next pending job. Do not retry that job in the same run.
- Count failed as well as successful job attempts toward a limit of 100 per run. When that limit is reached, mark remaining pending entries from that run `[-]`.
- Use checklist states consistently: `[ ]` pending; `[x]` successfully parsed and durably saved; `[e]` failed, excluded from current processing; `[-]` deliberately skipped, excluded from current processing. Preserve existing checked entries, including the importer's accepted uppercase `[X]`.
- Persist each successful result before marking `[x]` or proceeding. Preserve records across batches and subsequent runs; never replace the accumulated output with only the current batch. Reconcile already saved job IDs without another network fetch, even if a checklist update was interrupted. Stop on storage failure rather than continue without durable progress.
- Cache fetched job-page HTML durably before extraction, in a configurable folder defaulting to `datasets/cache`, with one HTML file per LinkedIn job ID. Use an existing saved job record first, then an existing cached page, and contact LinkedIn only when neither exists. Preserve cached job pages even when extraction fails, so a corrected parser can later process them locally without another download. Rate-limit responses, login pages, and other error content must not be treated as successfully retrieved job descriptions.
- The cache enables local recovery and future reprocessing; it does not change the current exclusion of `[e]` entries or introduce automatic retries. Successfully saved job records are not parsed again during normal runs.
- Extend the importer's checklist reader to accept and preserve `[e]` and `[-]`, retaining job-ID deduplication across all supported states.
- Document importer, parser, and comparator as separate independently callable operations, with one runbook per operation linked from `backend/README.md`. Cover both CLI and existing/new importable script entry points without introducing a global orchestration engine.
- Use the confirmed production module names `job_parser.py` and `batch_processor.py`. Only after implementation and verification are complete, remove the superseded `parser.py`, `parser2.py`, and `parser3.py` spikes as the final apply task.

## Capabilities

### New Capabilities

- `linkedin-job-parsing`: Typed extraction of LinkedIn job content from imported checklist entries, paced URL-list processing, bounded runs, durable raw-page caching, output persistence, and resumable checklist progress.

### Modified Capabilities

- `linkedin-alert-import`: Preserve parser-owned error and skipped states when reading the checklist and deduplicating newly imported links.

## Impact

- `backend/src/roleblip/cli.py`: add the batch-processing command and its input, output, batch-size, and cache-folder options.
- `backend/src/roleblip/linkedin/`: integrate the user-tested extraction approach with typed records and batch processing; the spikes are references, not verified production implementations.
- `backend/src/roleblip/gmail/checklist.py`: support the additional states without losing links or existing progress.
- `backend/tests/unit/`: offline coverage of selection order, state transitions, batch boundaries, timing, 429 handling, the attempt limit, importer compatibility, and persistence/recovery behavior, including cache reuse without network access and retention after extraction failure. No live LinkedIn traffic or real waits are needed for these tests.
- `backend/README.md` and per-operation runbooks: provide a linked operator index and document importer, parser, and comparator invocation, inputs, outputs, failure handling, and script usage. The parser runbook includes states, semantic validation, potentially long runs, pacing, cache location and reuse, and recovery guarantees and limitations.
- Local storage: retain fetched job-page HTML separately from the checklist and final JSON, using `datasets/cache` by default. This is a new requirement, not an existing cache verified in the spikes.
- Pydantic and Beautiful Soup are already declared dependencies. Both spikes import `requests`, but it is not directly declared in `backend/pyproject.toml`; design must account for the production HTTP dependency.
- This process fetches LinkedIn content, rather than performing CV comparison or model-based enrichment.

## Evidence and Limits

- `backend/src/roleblip/gmail/checklist.py`, `_CHECKLIST_ENTRY_PATTERN`, `_existing_job_ids`, and `append_new_jobs`: existing entries use `- [ ] <URL>`; only blank, lowercase checked, and uppercase checked states are accepted; deduplication uses the numeric job ID; new entries are appended. Writes already use a temporary file, file synchronization, and replacement for the checklist alone, not a transaction spanning checklist and JSON.
- `backend/src/roleblip/linkedin/parser2.py`, `parsear_oferta_linkedin`: accepts one URL, fetches `https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}`, and returns the eight agreed fields. It contains no batching or pacing. When title and description are both absent, it prints a diagnostic but still returns a record.
- `backend/src/roleblip/linkedin/parser3.py`, `pausa_humana_larga` and `procesar_lista_ofertas`: demonstrates list processing, per-URL pauses, and incremental JSON writes. However, it shuffles URLs, builds a malformed request URL, sleeps a fixed 900 seconds on 429 before returning no result, catches all exceptions, starts a fresh result list for each call, and executes example requests at module import. Its behavior must not be copied wholesale.
- `openspec/specs/linkedin-alert-import/spec.md`: specifies job-ID deduplication and preservation of existing checklist URLs and checkbox states; the new states require an explicit compatibility extension.
- The user's successful experience with `parser2.py` and lack of execution of `parser3.py` are user reports. Neither spike was executed against LinkedIn during this exploration.
- Recovery guarantee: durably saved job records are reused without fetching or parsing again; durably cached pages allow local extraction without another fetch. A crash after receiving a response but before its first durable write remains an unavoidable gap; this proposal does not claim absolute exactly-once fetching under every crash.
- `backend/src/roleblip/comparison/__init__.py`, `compare_texts` and `_validate_evidence`: existing script-callable async operation with separate structural validation and evidence checks. Pydantic can also express semantic constraints, but this change deliberately keeps its explicit OK/KO acceptance policy separate.

## Resolved Questions

- **Successful extraction:** preserve `parser2.py` extraction and apply the separate semantic rule above before accepting a result. Other extracted fields remain optional or empty as appropriate.
- **Error retries:** `[e]` entries are excluded in this version, with or without a cached page. A future retry feature is out of scope, not an unresolved requirement for this change.
- **Recovery:** the configurable raw-page cache is confirmed; it is separate from checklist state and final records. No exactly-once guarantee is claimed before the first durable write.
- No unresolved product decisions remain from the exploration. Technical choices and limitations are documented in the design for review.

## Non-goals

- Archiving the change without separate user approval.
- Adding category, affinity, CV matching, or other enrichment fields or processors.
- Retrying `[e]` entries or reconsidering `[-]` entries in this version.
- Shuffling jobs or concurrent URL requests.
- Changing Gmail authentication, message selection, or processed-label behavior.
- Claiming random pacing prevents LinkedIn rate limits or guarantees continued access.
