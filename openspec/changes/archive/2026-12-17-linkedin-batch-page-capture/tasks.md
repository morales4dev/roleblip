# Tasks

## 1. Reusable Playwright batch capture

- [x] 1.1 Add a batch capture iterator in `roleblip.util.capture_page` that reuses one persistent Chrome context and page, reports individual navigation outcomes, closes the context on all exits, and preserves the single-URL CLI; add offline coverage in `tests/unit/test_capture_page.py` (execution deferred to task 4.1).
- [x] 1.2 Declare `playwright>=1.50,<2` as a backend runtime dependency and update `backend/uv.lock`; verify the package is represented in the lockfile without installing or testing it on this machine.
- [x] 1.3 Ignore `perfil_chrome_linkedin/` in `.gitignore` and update `backend/runbooks/capture-page.md` with the persistent Chrome prerequisite, local profile behavior, and single/batch invocation; verify the profile path is ignored with `git check-ignore` and the documented commands match the CLI.

## 2. Cache-aware LinkedIn fetcher

- [x] 2.1 Refactor `roleblip.linkedin.page_fetcher` into a `LinkedInPageFetcher` coordinator with immutable, disjoint ready/failure/rate-limit outcomes; preserve cache reuse, one capture-iterator consumption, ordered per-page atomic persistence, RoleBlip pacing, and rate-limit handling; reject a final LinkedIn URL that does not identify the requested job ID before caching; cover these cases and existing failure paths in offline fetcher tests (execution deferred to task 4.1).

## 3. Parser and orchestrator integration

- [x] 3.1 Refactor `roleblip.linkedin.job_parser` to parse a single job from cached HTML without network access, retaining extraction and semantic validation behavior; add focused parser tests that assert no network calls (execution deferred to task 4.1).
- [x] 3.2 Update `roleblip.linkedin.batch_processor` to use `LinkedInPageFetcher` and handle its explicit outcome types; validate the full ordered outcome-ID list before parsing or committing any job; preserve capture-before-parse ordering and checklist semantics; cover mismatched IDs, partial failures, and cached-page recovery in batch tests (execution deferred to task 4.1).
- [x] 3.3 Update `backend/runbooks/parser.md` to document the capture-then-parse flow, browser/profile prerequisite, cache reuse, redirected job-ID validation, full outcome-ID validation before per-job commits, per-job `[e]` outcomes, persistence failures, and unchanged pacing/attempt limits; verify runbook links and documented CLI/Python invocations.

## 4. Integration verification

- [ ] 4.1 On the designated test machine, run the complete offline backend unit suite and `openspec validate linkedin-batch-page-capture --strict`; resolve any failures or spec-format warnings. Do not run these checks on the current machine.
