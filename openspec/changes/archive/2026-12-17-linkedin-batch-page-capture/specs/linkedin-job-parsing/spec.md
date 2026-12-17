# Spec Delta

## MODIFIED Requirements

### Requirement: Bound batches and total attempts
The operation SHALL select eligible URLs in reverse checklist order and submit them together to the capture stage. The capture stage SHALL process them in configurable batches, defaulting to 10 and never exceeding 10. The operation SHALL attempt at most 100 jobs per invocation, counting successes and failures. On reaching that limit it SHALL mark remaining pending entries from that invocation `[-]`.

#### Scenario: More than one hundred pending jobs
- **WHEN** the invocation has 125 pending jobs and the default batch size
- **THEN** it submits the bottommost 100 URLs to the capture stage in one call, which processes ten batches of at most ten
- **AND** after capture completes, it processes ready pages and marks failed captures `[e]`
- **AND** both successful and failed jobs count toward 100
- **AND** the other 25 pending entries become `[-]`, without changing existing completed or failed entries

#### Scenario: Partial final batch
- **WHEN** 13 jobs require attempts with the default batch size
- **THEN** the capture stage processes batches of ten and three in that order before parsing begins

#### Scenario: Invalid batch size
- **WHEN** a batch size outside the range 1 through 10 is supplied
- **THEN** the operation reports a configuration error before making requests or changing files

### Requirement: Apply two levels of pacing
The capture stage SHALL process each batch sequentially with a random 1-4-minute pause between consecutive URLs. It SHALL apply a separate random 5-45-minute pause between batches. Normal pacing SHALL NOT add a pause after the final URL of a batch or after the final batch.

#### Scenario: Two full batches
- **WHEN** two batches of ten URLs are captured
- **THEN** there are nine within-batch pauses per batch, each between 60 and 240 seconds
- **AND** there is one between-batch pause between 300 and 2700 seconds
- **AND** no extra occasional long breaks or shuffling are introduced

#### Scenario: No work or one job
- **WHEN** the invocation has no pending work or only one job to attempt
- **THEN** no normal within-batch or between-batch pause is performed

### Requirement: Handle rate limits without retrying the affected job
On HTTP 429, the capture stage SHALL preserve prior results, wait a random 15-30 minutes or longer if required by a valid `Retry-After`, and continue with the next pending job when one remains. It SHALL return a rate-limit outcome without caching the response. The orchestrator SHALL mark the affected job `[e]` after the capture stage returns all outcomes.

#### Scenario: Rate limit without a server deadline
- **WHEN** LinkedIn returns HTTP 429 without a usable `Retry-After`
- **THEN** the capture stage waits between 900 and 1800 seconds before another request and returns a rate-limit outcome for that job
- **AND** after capture completes, the job becomes `[e]` and is not retried in that invocation

#### Scenario: Longer server-requested cooldown
- **WHEN** LinkedIn returns HTTP 429 with a valid `Retry-After` requiring at least 2400 seconds
- **THEN** no subsequent request occurs before that deadline
- **AND** existing cached pages and saved job records remain intact

#### Scenario: Interruption before capture outcomes are returned
- **WHEN** an invocation is interrupted during a rate-limit cooldown before the capture stage returns its outcomes
- **THEN** the affected checklist entry remains pending and can be attempted in a later invocation
- **AND** already cached pages and saved job records remain intact

### Requirement: Retain fetched pages before extraction
The capture stage SHALL resolve each eligible job's HTML from the cache or network and durably cache each newly retrieved page before returning its result. The operation SHALL begin parsing only after the capture stage has returned outcomes for the submitted URLs. A saved record SHALL take precedence over a cached page, and a cached page over a new fetch.

#### Scenario: Page is cached but no final record exists
- **WHEN** an eligible pending job has cached HTML but no saved job record
- **THEN** the capture stage returns a ready outcome without contacting LinkedIn
- **AND** after capture completes, the parser extracts from the local page and that extraction counts as one job attempt

#### Scenario: Markup no longer matches the extractor
- **WHEN** fetched job-page HTML is saved but the extractor cannot produce an accepted record
- **THEN** the job becomes `[e]` and the HTML remains available for future local investigation or processing
- **AND** this invocation does not retry the job

#### Scenario: Error response instead of a job
- **WHEN** fetching fails or the response is identified as a rate-limit, login, or other error page
- **THEN** the job becomes `[e]` and no successful job record is produced
- **AND** the response is not treated as a successfully retrieved job description

#### Scenario: Redirect resolves to a different job
- **WHEN** a successful response redirects to a LinkedIn URL that does not identify the requested numeric job ID or identifies a different one
- **THEN** the capture returns a failed outcome for the requested job
- **AND** the response HTML is not cached or parsed as that job
- **AND** after capture completes, the requested job becomes `[e]`

## ADDED Requirements

### Requirement: Report capture outcomes per job
The capture stage SHALL return a distinct ready or failed outcome for every submitted job URL, associating each outcome with its job, and SHALL continue after an individual capture failure. Before parsing or committing per-job state, the orchestrator SHALL verify that the complete ordered outcome job-ID list matches the submitted job-ID list.

#### Scenario: One capture fails in a batch
- **WHEN** one URL cannot be captured while other URLs in the submitted batch can be captured
- **THEN** the operation identifies the failed job, marks it `[e]`, and continues processing the other ready pages
- **AND** each newly retrieved ready page remains cached

#### Scenario: Outcome identity or order mismatch
- **WHEN** the returned outcome job IDs do not exactly match the submitted job IDs in order
- **THEN** the operation aborts before parsing or committing per-job records or checklist states
