# Tasks

Apply is explicitly authorized. Follow [design.md](design.md) and both capability specifications. Use the confirmed production names `job_parser.py` and `batch_processor.py`; keep all three existing spikes until the final cleanup task. For testable behavior, write and observe a failing offline test before production changes; mock HTTP, random draws, clocks, and sleeping.

## 1. Establish per-operation runbooks

- [x] 1.1 Create `backend/runbooks/importer.md` by moving the existing operation-specific Gmail setup, invocation, diagnostics, privacy, and failure guidance from the backend README; add Python-script usage of the existing authentication/service/import functions. Verify every current operational instruction remains accessible and examples match actual signatures and CLI help, without contacting Gmail.
- [x] 1.2 Create `backend/runbooks/comparator.md` with the existing CLI and async `compare_texts` script usage, input format, output, provider setup, privacy/cost guidance, and failure behavior. Verify examples against the current CLI and comparison code and existing offline tests; do not make a live model call.
- [x] 1.3 Retain shared setup in `backend/README.md` and link the two delivered runbooks. Verify both relative links resolve and neither document claims an implemented global engine or direct consumption of parser JSON by the comparator.

## 2. Add typed content and semantic validation

- [x] 2.1 Write failing tests, then introduce the two Pydantic record models and separate OK/KO semantic validator. Verify valid partial optional data passes, each of the four required fields rejects empty/whitespace/null content as applicable, and wrong types fail structural validation without coercion; run the focused model/validator tests.
- [x] 2.2 Extract parser2's HTML-to-content logic into import-safe production code without changing its selectors or text formatting. Verify offline synthetic HTML fixtures cover a complete record and a changed/missing-markup result, and importing production modules performs no HTTP requests or sleeps.
- [x] 2.3 Start `backend/runbooks/parser.md` with the source-content model, realistic JSON example, independent type versus semantic validation, and exact OK/KO acceptance rule. Verify the example passes the new validation tests and the documented optional fields match the models.

## 3. Preserve checklist, cache, and output data

- [x] 3.1 Extend the checklist reader/writer with `[e]` and `[-]` support and state updates using the existing URL/job-ID validation. Write failing cases first and verify new and existing `test_gmail_checklist.py` tests preserve all supported states, URLs, notes, newline style, and deduplication across those states.
- [x] 3.2 Implement narrow durable replacement for checklist, cached HTML, and accumulated JSON, reusing/extracting existing atomic-write code where appropriate. Verify fault-injection tests around write, synchronization, and replacement failures leave committed data readable, stop progress, and never truncate the destination in place.
- [x] 3.3 Add output preflight, preservation of existing records/fields, unique job-ID checks, and saved-record reconciliation. Verify focused tests for two batches and a second invocation retain prior objects unchanged, saved IDs cause no HTTP/extraction, pending entries become `[x]` after reconciliation, and invalid/conflicting output or inconsistent checked state fails without rebuilding it.
- [x] 3.4 Add the configurable per-job HTML cache, with default repository-root `datasets/cache`, and reject unsafe/aliased persistent destinations. Verify cached eligible jobs avoid HTTP, malformed/new markup remains cached after KO, cache-write failure prevents extraction, and interrupted processing after cache commit resumes locally.
- [x] 3.5 Ignore the default cache directory in Git and extend the importer/parser runbooks with new state meanings, cache precedence and paths, cumulative output policy, durable write order, single-writer restrictions, and honest recovery limits. Verify the ignore rule matches only the intended cache location, documented links resolve, and examples distinguish default-root paths from explicit caller-relative paths.

## 4. Implement fetching and paced URL-list processing

- [x] 4.1 Declare Requests as a direct dependency with uv and update the lockfile without unrelated upgrades. Implement the parser2 guest endpoint and request timeout behind mockable HTTP I/O. Verify dependency resolution with the locked environment and focused request tests; do not execute either spike against LinkedIn.
- [x] 4.2 Implement ordered list processing that yields each job's typed result for immediate persistence, reuses cached HTML, and durably caches fetched pages before extraction. Verify failure-first tests prove the next URL is not fetched before the prior outcome is handled, known HTTP/login errors are not accepted as jobs, and a selector failure retains raw HTML.
- [x] 4.3 Implement the parser-owned random 60-240-second between-URL pauses with no shuffle or occasional extra breaks. Verify mocked-sleeper tests measure boundaries and placement, including zero/one URL and no normal pause after a batch's final URL.
- [x] 4.4 Implement explicit HTTP 429 outcomes, random 900-1800-second cooldowns, and longer valid `Retry-After` delay-seconds/HTTP-date values, with explicit reporting for invalid headers and no retries. Verify mocked-clock tests cover each form, final-job cooldown, no duplicate attempt, and preservation of earlier results.
- [x] 4.5 Document the URL-list processing contract, HTTP versus semantic failures, exact within-batch and 429 pacing, and retained raw-page limitations in the parser runbook. Verify documented examples/signatures match the delivered list API and the delay descriptions match the mocked timing tests.

## 5. Integrate bounded runs, script API, and CLI

- [x] 5.1 Implement the outer batch operation and script-callable `parse_jobs`: reconcile saved successes, snapshot pending entries bottom-to-top, dispatch lists of 1-10, commit each outcome before advancing, and stop at 100 attempts. Verify focused tests cover mixed states, 13-job and 125-job queues, a non-default batch size, failures/cache hits counting as attempts, and saved-ID reconciliation not counting as an attempt.
- [x] 5.2 Implement the outer random 300-2700-second between-batch pauses and normal-cap transition of remaining pending entries to `[-]`. Verify exact pause counts/ranges, no pause after the final batch, separate 429 cooldown scheduling, and interruption/storage failure leaving unattempted entries pending rather than skipped.
- [x] 5.3 Add `parse-jobs` CLI dispatch with explicit `--input`, `--output`, `--batch-size`, and `--cache-dir` options, typed configuration, structured progress/error reports, and script-usable result summaries. Extend `test_cli.py` with failing cases first; verify CLI/script parity, invalid configuration stopping before I/O, explicit partial-failure status, and continued importer/comparator dispatch.
- [x] 5.4 Complete the parser runbook with tested CLI and script examples, state transitions, cumulative JSON policy, cache/validation behavior, the attempt cap, all delay layers, estimated long-run duration, storage-failure recovery, and no `[e]` retries. Link it from the backend README alongside importer/comparator; verify all three links and examples against help, signatures, and offline behavior, without a live service run.

## 6. Verify integrated behavior and planning conformance

- [x] 6.1 Run an offline end-to-end harness covering two batches, existing output, a cached page, a KO result, a mocked 429, and restart after JSON commit but before checklist update. Verify old records and raw pages remain intact, saved successes are neither fetched nor extracted again, and all state/delay expectations match the specifications.
- [x] 6.2 Run the affected tests first, then the required repository offline gate from `backend/` with `uv run --locked python -m pytest tests/unit`. Verify all tests pass without network access, provider credentials, or real waits, and importer/comparator regressions remain covered.
- [x] 6.3 Run `openspec validate add-linkedin-batch-parser --type change --strict` and inspect the final diff. Verify strict validation passes and implementation/docs remain within this change, with all three original parser spikes still untouched at this point.
- [x] 6.4 As the final apply task after every preceding task passes, delete exactly `backend/src/roleblip/linkedin/parser.py`, `backend/src/roleblip/linkedin/parser2.py`, and `backend/src/roleblip/linkedin/parser3.py`, as explicitly authorized. Verify no runtime imports depend on them, only `job_parser.py` and `batch_processor.py` serve the new processing roles, the offline unit gate and strict OpenSpec validation still pass, and no dataset/cache/output files are removed.

## Workflow follow-up

- Apply was explicitly authorized after planning review; preserve the final-task ordering of spike removal.
- Archive only after implementation, verification, and separate explicit user approval; do not archive during apply.
