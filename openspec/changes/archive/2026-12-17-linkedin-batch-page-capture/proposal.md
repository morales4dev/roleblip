# Proposal

## Why

The LinkedIn parser currently owns both page retrieval and extraction, opening network work in the parsing flow. Reusing one Playwright browser session to capture all eligible pages in a run reduces repeated browser startup while keeping retrieval, parsing, and orchestration responsibilities distinct.

## What Changes

- Add a batch page-capture operation that receives the run's eligible job URLs once, reuses one Playwright browser context and page, and processes URLs sequentially in bounded batches.
- Make capture cache-aware: reuse existing cached HTML; otherwise capture and durably cache each page before reporting it ready.
- Return an explicit outcome for each job so one page failure does not obscure other results. Persistence failures remain fatal to the run.
- Keep job eligibility, saved-record precedence, parsing, validation, and alert-state updates in the orchestrator/parser flow. The parser reads cached HTML and does not fetch URLs.
- Preserve existing pacing, `[x]`/`[e]` meanings, and no-retry-within-one-invocation behavior while committing capture failures after the full capture call returns.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `linkedin-job-parsing`: capture eligible pages through one cache-aware Playwright batch operation, with per-job outcomes and durable progress.

## Impact

- Add a LinkedIn-specific `roleblip.linkedin.page_fetcher`; affected backend areas also include `roleblip.linkedin.batch_processor`, `roleblip.linkedin.job_parser`, `roleblip.linkedin.storage`, and `roleblip.util.capture_page`.
- Declare Playwright as a backend runtime dependency and update `backend/uv.lock`.
- Playwright remains the browser automation mechanism. The capture run reuses the supplied persistent Chrome context and page (`channel="chrome"`, `headless=False`, and `./perfil_chrome_linkedin`); automation-concealment flags are not part of this change.
- `.gitignore` will exclude the persistent profile directory so browser session data is not committed. Unit tests and the parser and capture-page runbooks will cover batch outcomes, browser prerequisites, cache reuse, capture failures, and durable per-page progress.

## Non-goals

- Changing job extraction fields, semantic acceptance rules, attempt limits, or checklist states.
- Increasing concurrency or changing existing pacing intervals.
- Adding browser automation intended to evade access controls or detection.
