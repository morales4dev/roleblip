# Design

## Context

See `proposal.md` for motivation. Today, the batch processor selects jobs and consumes parser outcomes one at a time; the parser checks `JobStore` for cached HTML and fetches misses with `requests`. The standalone capture utility opens a browser for one URL and writes to a caller-provided path. The spec delta in `specs/linkedin-job-parsing/spec.md` defines the new observable batch and recovery behavior.

## Goals / Non-Goals

**Goals:**

- Capture all selected URLs in one fetcher invocation and reuse one persistent Playwright context and page for the capture phase.
- Keep cache lookup and durable writes in the LinkedIn fetcher/`JobStore` path, while keeping browser lifecycle mechanics in the capture utility.
- Return an ordered outcome for each selected job before the orchestrator begins parsing.
- Preserve existing pacing, attempt limits, record durability, and checklist-state semantics.

**Non-Goals:**

- Concurrent page navigation or parallel browser contexts.
- Changing the HTML extraction or semantic validation rules.
- Changing the browser to a different automation library or adding automation-concealment behavior.

## Decisions

### Separate LinkedIn retrieval policy from browser mechanics

Add a LinkedIn-specific `LinkedInPageFetcher` that accepts `JobStore`, batch settings, and diagnostics, then fetches an ordered set of eligible jobs in one call. It resolves saved-record and cache precedence, skips browser work for cached pages, sends only cache misses to the capture utility, writes each successful capture through `JobStore.save_page`, and returns one ordered outcome per requested job. This keeps LinkedIn IDs, cache paths, and persistence policy out of the generic utility.

The capture utility exposes a batch-oriented iterator over URLs. It yields one page result at a time while keeping its Playwright context open; the LinkedIn fetcher consumes the iterator fully and caches each successful page before advancing. The existing single-URL CLI remains available as a one-item use of the same capture mechanism.

Fetch results use immutable, disjoint types for ready pages, ordinary failures, and rate limits. This prevents invalid combinations of optional source/error fields and rate-limit flags. The fetcher remains the single coordinator for cache resolution, ordered capture, per-page persistence, diagnostics, and pacing; browser lifecycle mechanics remain in the capture utility.

Before caching a successful capture, the fetcher validates that the final LinkedIn URL identifies the requested numeric job ID. It accepts both `/comm/jobs/view/{id}` and `/jobs/view/{id}` URL paths, with an optional trailing slash or slug; a different or unrecognizable ID is a per-job failure and is not cached.

**Alternative considered:** Put `JobStore` lookups and writes directly into `util.capture_page`. Rejected because it would couple a reusable browser utility to LinkedIn-specific storage and job-ID rules.

### Reuse the supplied persistent Chrome session

For a run with at least one cache miss, the capture utility starts one `sync_playwright` session and one persistent Chromium context using the supplied settings: `channel="chrome"`, `headless=False`, and `user_data_dir="./perfil_chrome_linkedin"`. It reuses one `Page` for sequential navigation and closes the context in `finally`. The profile path remains relative to the process working directory as requested; `.gitignore` must exclude `perfil_chrome_linkedin/`. No automation-concealment argument is used.

If every requested page is cached, the fetcher does not start Playwright. A missing Chrome installation, a profile lock, or a browser startup failure is an explicit run-level failure rather than a per-job `[e]`.

**Alternative considered:** Launch a fresh browser for every URL or use an ephemeral context. Rejected because it defeats the requested session reuse and persistent profile behavior.

### Capture before parsing; commit cache one page at a time

The orchestrator calls the LinkedIn fetcher once with all selected eligible jobs. The fetcher internally applies the configured batch size and existing RoleBlip pacing; it does not adopt the example script's shorter delays. For each network success, it atomically saves the HTML before continuing. Only after all per-job capture outcomes are available does the orchestrator process them in order:

1. A failed capture is reported and its alert is marked `[e]`.
2. A ready capture is read from the cache and passed to the single-job parser.
3. Parse or validation failure marks `[e]`; accepted content is durably saved before the alert is marked `[x]`.

Before step 1, the orchestrator verifies that the complete ordered outcome job-ID list matches the selected job-ID list; a mismatch aborts before per-job parsing, record writes, or checklist updates. The fetcher independently checks capture URL ordering and final-page job identity before caching.

Expected page-level navigation or response failures become per-job outcomes so other jobs can proceed. Rate limits retain the current `Retry-After` handling and cooldown, but the orchestrator marks `[e]` only after the complete capture call returns. Cache, output, or checklist persistence errors, and browser startup failures, abort explicitly rather than being converted to `[e]`.

**Alternative considered:** Capture and parse each URL before navigating to the next. Rejected because the browser-capture phase would no longer be a single complete batch before parsing, contrary to the agreed responsibility boundary.

### Keep the existing persistence model

`JobStore` remains the authority for saved records and cached page files. Existing cache paths and output formats do not change. Since each page is committed as soon as it is captured, interruption during capture leaves completed pages reusable; interruption after the full capture phase leaves all ready pages available for local parsing on the next run.

## Risks / Trade-offs

- [The persistent profile contains browser session data and can be locked by another Chrome process] → Keep the profile directory ignored by Git, document that only one capture run can use it at a time, and report startup/profile errors explicitly.
- [A changed page layout or readiness selector can fail individual captures] → Report failures by job ID, continue the batch for other jobs, and retain successfully captured HTML for local parser investigation.
- [All selected pages are captured before extraction starts, so more cache files may exist before any alerts are updated] → Persist each page immediately and rely on cache reuse for recovery; preserve record-before-`[x]` ordering during the later parse phase.
- [A process interrupted during a 429 cooldown has not yet returned the capture outcome, so that alert remains `[ ]` and may be attempted on a later invocation] → This follows the selected batch-level state-commit boundary; the 429 is still never retried within the same invocation.
- [The persistent Chrome channel may be unavailable on another machine] → Document Chrome as a parser prerequisite and fail with an explicit browser setup error.

## Migration Plan

- Keep the existing cache directory, per-job HTML filenames, job-record JSON, and checklist formats unchanged.
- Preserve the single-URL capture CLI by delegating it to a one-item batch.
- No data migration is required. On rollback, already cached HTML and saved records remain readable by the current parser.
