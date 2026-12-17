# Design

## Context

See [proposal.md](proposal.md) for motivation and confirmed scope, and the [parsing specification](specs/linkedin-job-parsing/spec.md) and [importer delta](specs/linkedin-alert-import/spec.md) for behavior.

The design condition applies: this change crosses the CLI, importer-owned checklist, new parser code, and multiple persistent files. Recovery ordering needs to be specified before implementation.

Relevant evidence:

- `backend/src/roleblip/linkedin/parser2.py:7-74` combines HTTP fetching and extraction. Its endpoint, selectors, text handling, and returned fields are the user-tested reference. Its completeness diagnostic does not reject the result.
- `backend/src/roleblip/linkedin/parser3.py:59-164` supplies pacing/list-processing ideas, not a production implementation. Its shuffled list, malformed endpoint, fixed 429 pause, broad catch, per-call output list, and import-time example are not adopted.
- `backend/src/roleblip/gmail/checklist.py:10-11,28-120` defines a repository-root default checklist, append ordering, format checks, job-ID deduplication, and atomic replacement. It has no cross-file transaction.
- `backend/src/roleblip/cli.py:36-67,116-146` dispatches operations through argparse and imports operation-specific code inside the selected command.
- `backend/src/roleblip/comparison/__init__.py:100-116,161-200` already separates semantic evidence checks from Pydantic response validation and exposes an async script operation.
- `backend/pyproject.toml:10-26` already declares Pydantic and Beautiful Soup, but not Requests. `backend/uv.lock:1464-1465` resolves Requests 2.34.2.
- `backend/README.md` is currently the combined operator runbook. No runbook-named files were found in the repository during exploration.

These are source observations, not live LinkedIn verification. The technical choices below are proposed for review; they are not attributed to the user as previously specified implementation details.

## Goals / Non-Goals

**Goals**

- Separate fetching, extraction, semantic acceptance, and durable completion.
- Make every committed success recoverable independently of the checklist mark.
- Keep script and CLI behavior identical and unit-testable without requests or real sleeps.

**Non-goals**

- New extraction heuristics unrelated to preserving parser2 behavior.
- A retry/replay command, cache expiry, automatic cache eviction, or overwriting saved successes.
- A database, background service, shared orchestration engine, or concurrent-writer support.
- Changes to importer authentication or comparator behavior.

## Decisions

### 1. Keep a small synchronous operation boundary

Expose `parse_jobs` from the LinkedIn package for Python scripts, with explicit input, output, batch-size, and cache-folder arguments. Dispatch it from `roleblip parse-jobs --input ... --output ... --batch-size 10 --cache-dir ...`. Input and output are required; batch size defaults to 10 and accepts 1-10, honoring the original maximum of ten.

Resolve the default cache to the repository-root `datasets/cache`, following the existing root-relative checklist convention. Explicit relative CLI paths are resolved from the caller's working directory; document both rules so calls from `backend/` do not create an accidental second default cache.

Use focused modules under `backend/src/roleblip/linkedin/`: `models.py` for models/semantic validation, `job_parser.py` for extraction and URL-list processing, `batch_processor.py` for outer orchestration, and `storage.py` for persistence. The user explicitly confirmed `job_parser.py` and `batch_processor.py`; do not name a new production module `parser.py`. The production package must not import or execute any spike.

Keep the existing `parser.py`, `parser2.py`, and `parser3.py` as references during implementation. As the final task, after all other apply work and verification succeeds, delete exactly these three superseded files and rerun the offline checks. The user explicitly authorized that cleanup, including the untracked parser3 spike; preserve all datasets, cached pages, and output records.

Alternative: putting everything in the CLI or introducing an async task engine would obscure recovery and pacing ownership. This operation is sequential blocking I/O and does not need a model loop or a new async framework; the existing async comparator remains unchanged.

### 2. Preserve extraction and add an independent semantic policy

Separate parser2's HTML-to-content logic from its HTTP request. Preserve its selectors, ordered company/location extraction, criteria mapping, and description formatting. Use its guest-job endpoint and 15-second request timeout.

Use Pydantic `LinkedInJobContent` and `JobDescription` at the Python/JSON boundary. The source content has:

| Field | Structural type |
|---|---|
| `job_id` | string |
| `title`, `company`, `location` | string or null |
| `posted_time`, `applicants`, `about_the_job` | string or null |
| `criteria` | string-to-string mapping |

Keep a separate semantic function returning an explicit OK/KO result. It checks stripped content in `job_id`, `title`, `company`, and `about_the_job`; it neither scores quality nor requires other fields. Do not silently coerce invalid field types into acceptable strings. Confirm that record identity matches the job ID being processed before committing it.

Pydantic is capable of semantic validation; a separate function is a deliberate policy boundary, not a library limitation. An OK record becomes successful only after persistence. A KO record adds no final JSON object, retains cached HTML, and becomes `[e]`. Fetch/extraction/type failures are explicit job errors without a fabricated semantic OK result.

Alternative: changing parser2 selectors or silently inventing missing content would depart from the tested baseline; accepting every structurally valid object would ignore the agreed acceptance rule.

### 3. Cache raw pages, not only extracted results

Use `<cache-dir>/<numeric-job-id>.html`, separate from the final JSON and checklist. Validate IDs through the existing LinkedIn URL helper rather than deriving file paths from arbitrary URLs.

For eligible pending work, consult stores in this order:

```text
Successful JSON record exists --> reconcile [x], no attempt
             |
             no
             v
Cached HTML exists -----------> extract locally, one attempt
             |
             no
             v
Fetch --> durably cache HTML --> extract, one attempt
```

Save successful HTTP page bodies before extraction so a selector failure does not destroy the very HTML needed to fix it. Retain cached HTML after both OK and KO. There is no automatic freshness check or deletion in this change.

HTTP errors are not reusable job pages. Reject recognizable login/error redirects or responses explicitly, but do not claim perfect login/challenge detection from HTTP 200 alone. Unknown HTML can be retained as a raw candidate; caching it is not acceptance, and only the four-field semantic rule can produce a successful record. Do not discard an unfamiliar page merely because selectors no longer match.

Use Requests as in parser2 and declare it directly in `pyproject.toml`, updating `uv.lock` with uv. Do not copy browser-profile rotation or randomized referrers from parser3; they are unnecessary to the agreed extraction and pacing behavior.

Alternative: caching only validated records cannot recover when markup changes; caching only after extraction would reopen the same loss window.

### 4. Commit output before checklist state, one job at a time

Load and structurally validate existing output before requests; keep all existing records and reject duplicate/conflicting IDs or malformed output rather than selecting a winner. Preserve stored fields when appending, including any existing additional fields, instead of reserializing them away. Absence of the output means a new collection; an unreadable or invalid existing file is never treated as absence.

For each new job:

1. Reuse or durably save the raw page.
2. Extract, structurally validate, and run the semantic validator.
3. If OK, durably replace the accumulated JSON with the prior records plus this one.
4. Persist `[x]` only after step 3. If KO or a job-level fetch/extraction failure, persist `[e]` and report its reason.
5. Only then proceed to the next URL.

The parser's batch interface yields individual typed outcomes rather than withholding a whole list until the end. The outer processor persists each yielded outcome before requesting the next one. Typed 429 outcomes carry cooldown information without hiding it inside an unreported `None`. Filesystem failures propagate as fatal storage errors rather than being caught as ordinary job failures.

Reuse/extract the checklist's narrow atomic-write mechanism where appropriate: temporary file in the destination directory, restrictive permissions, complete write, flush and file synchronization, atomic replacement, and directory synchronization for the supported Linux environment. Apply it to cache, JSON, and checklist updates, without inventing a general storage framework. Never truncate a committed destination in place.

At startup, reconcile pending entries whose IDs are already saved before counting or forming batches. Checked entries are never refetched to repair a missing output; report inconsistent completed state so the operator can locate the correct output. Reject aliased input/output/cache destinations before writes.

This is ordered recovery, not a transaction spanning three stores. A crash after cache commit allows local extraction; after JSON commit it allows checklist reconciliation without extraction. A crash before any durable response write can still require a fetch. Sudden process death between successful extraction and final-record commit can still require local extraction from cache. Filesystem/hardware failure and external deletion are not covered by an absolute no-loss guarantee.

Alternative: batch-only commits lose work on a later failure; checklist-first writes can falsely claim completion; silent rebuilding of invalid JSON risks losing saved records.

### 5. Own each delay at one layer

The list parser handles sequential per-URL pacing: a fresh uniform draw of 60-240 seconds between URLs in the same batch, without parser3's extra breaks. The outer processor handles uniform 300-2700-second pauses between batches. Do not add a per-URL pause at a batch boundary or a normal pause after the final batch.

On 429, first persist `[e]`, then apply a fresh uniform 900-1800-second cooldown, respecting a longer valid `Retry-After`. Handle both delay-seconds and HTTP-date forms. Invalid header values are reported and fall back explicitly to the agreed random cooldown. There is no retry of the affected URL and no automatic HTTP-adapter retry.

The 429 cooldown is separate from normal pacing: apply it even on the last attempted URL, as the confirmed rule says to wait on 429. If more work remains, the relevant normal intra-batch or inter-batch pause still applies at its own layer. This additive scheduling is a technical choice made explicit for review, not a guarantee of immunity from rate limits.

Inject/mock the sleeper, random draws, and clock in tests; do not make real waits part of verification.

### 6. Keep bounded progress and failures explicit

Snapshot pending entries after reconciling saved successes. An attempt means processing one selected job, from cache or network, not every internal HTTP operation. Both successful and failed attempts count; reconciliation does not. Stop at 100; only on reaching that cap normally mark unattempted pending entries from the snapshot `[-]`. An interruption or fatal storage error must not discard those entries.

Use existing URL validation and strict checklist parsing. Extend supported marks without rewriting URLs, headings, notes, newline style, or other entries. The importer continues deduplicating across all states.

Return an explicit run summary usable by scripts. CLI policy: zero for a completed run with no attempted-job errors, nonzero for partial job failures or fatal storage errors, and an input/configuration error for unusable arguments. Report stages, counts, validation reasons, and delay durations using structured events; avoid full tracked URLs and page bodies in logs.

Keep the existing single-writer operating constraint: do not run importer/parser concurrently or edit their files while running. Runbooks must state this limitation prominently; no new concurrency guarantee is implied.

### 7. Make README the index and runbooks the operational detail

Create these documents during implementation:

- `backend/runbooks/importer.md`: Gmail setup, CLI flags, existing `get_gmail_credentials`, `build_gmail_service`, and `import_linkedin_alerts` script usage, state preservation, diagnostics, and failures.
- `backend/runbooks/parser.md`: CLI and new script entry point, models and output example, semantic OK/KO, all states, exact delay ownership, limits, cache paths, durable ordering, interruption recovery, no error retries, and single-writer restrictions.
- `backend/runbooks/comparator.md`: existing CLI and async `compare_texts` usage, text inputs, provider setup, report output, failures, and privacy/cost notes.

Retain a concise backend README with shared installation/setup information and links to all three runbooks. Move operation-specific instructions without losing current OAuth, diagnostics, privacy, or failure guidance. The comparator still expects job-description text, not the parser's whole JSON file; document extraction of `source_content.about_the_job` when relevant, without claiming an automatic pipeline.

Alternative: extending the combined README indefinitely would make each independently callable operation harder to find and keep consistent.

## Risks / Trade-offs

- [LinkedIn markup or access policy changes] --> Preserve raw pages, keep the extractor replaceable, test with offline synthetic fixtures, and report KO/errors. Pacing does not guarantee access.
- [Long runtimes] --> Document that 100 jobs with default batches have 90 normal per-URL pauses and nine batch pauses: 135-765 minutes of normal waiting alone, before HTTP work and any 429 cooldowns.
- [Unbounded cache growth] --> No automatic cleanup that could destroy recovery material; document operator responsibility and Git-ignore the default cache directory.
- [Multiple-file interruption] --> Commit in the defined order and test recovery at each boundary; never claim an atomic cross-file transaction.
- [Wrong output or damaged persistent state] --> Fail visibly before requests rather than rebuild, reset checkmarks, or refetch completed jobs.
- [Stale or misleading cached HTML] --> No success is inferred from cache existence; apply structural and semantic checks, retain failure evidence, and exclude `[e]` thereafter.
- [Concurrent writers or external edits] --> Retain and document the existing unsupported-concurrency boundary; do not promise safety for competing processes.

## Migration Plan

1. Implement from failing offline tests, keeping existing importer and comparator behavior intact apart from the explicit new checklist states.
2. Add the direct HTTP dependency and lockfile update, production parser code, CLI dispatch, default-cache ignore rule, and runbooks.
3. Verify focused suites first, then the offline unit gate and strict OpenSpec validation. No live LinkedIn run is needed to accept the implementation.
4. Existing `[ ]`, `[x]`, and `[X]` checklists need no migration. Start with explicit input/output paths and preserve cache/output across runs.
5. Rolling back code does not roll back data: the old importer rejects `[e]` and `[-]`. Preserve all files; do not silently reset marks or delete records/cache to make older code accept them. Resolve compatibility before using an older importer.

No unresolved product questions remain. Technical choices above are reviewable design decisions, not implemented behavior.
