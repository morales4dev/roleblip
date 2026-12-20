# Spec Delta

## MODIFIED Requirements

### Requirement: Accept importer output
The operation SHALL accept a Markdown checklist through `--input` and a JSON destination through `--output`. It SHALL expose the same processing behavior to Python scripts without executing requests merely on import.

#### Scenario: Checklist produced by the importer
- **WHEN** the input contains entries in the form `- [ ] <URL>` produced by the importer
- **THEN** the operation reads those links directly without requiring an intermediate conversion

#### Scenario: Script invocation
- **WHEN** a Python script imports the operation
- **THEN** no fetching, processing, or sleeping occurs until the script explicitly invokes it
- **AND** invocation supports the same input, output, cache, batch-size, job-limit, and pacing configuration as the CLI

#### Scenario: Invalid input
- **WHEN** the checklist is missing, unreadable, or contains an ambiguous job entry
- **THEN** the operation reports an input error before fetching jobs or replacing stored data

### Requirement: Bound batches and total attempts
The operation SHALL select eligible URLs in reverse checklist order and submit them together to the capture stage. The capture stage SHALL process them in configurable batches, defaulting to 10 and never exceeding 10. The operation SHALL attempt at most the configured positive job limit per invocation, defaulting to 100 and counting successes and failures. On reaching that limit it SHALL mark remaining pending entries from that invocation `[-]`.

#### Scenario: More than one hundred pending jobs
- **WHEN** the invocation has 125 pending jobs and the default job limit and batch size
- **THEN** it submits the bottommost 100 URLs to the capture stage in one call, which processes ten batches of at most ten
- **AND** after capture completes, it processes ready pages and marks failed captures `[e]`
- **AND** both successful and failed attempts count toward 100
- **AND** the other 25 pending entries become `[-]`, without changing existing completed or failed entries

#### Scenario: Configured job limit
- **WHEN** the invocation has more pending jobs than a configured job limit
- **THEN** it attempts only the bottommost configured number of jobs
- **AND** it marks the remaining pending entries from that invocation `[-]`

#### Scenario: Partial final batch
- **WHEN** 13 jobs require attempts with the default batch size
- **THEN** the capture stage processes batches of ten and three in that order before parsing begins

#### Scenario: Invalid batch size
- **WHEN** a batch size outside the range 1 through 10 is supplied
- **THEN** the operation reports a configuration error before making requests or changing files

### Requirement: Apply two levels of pacing
The capture stage SHALL apply configurable random delays only to network fetches: a per-fetch delay within a batch and a separate delay between consecutive batches that contain cache misses. Their defaults SHALL be 60-240 seconds and 300-2700 seconds, respectively. Cache hits and cache-only batches SHALL NOT cause normal pacing delays, and no normal delay SHALL occur after the final network fetch.

#### Scenario: Two full batches
- **WHEN** two batches of ten URLs all require network fetches and default pacing is used
- **THEN** there are nine within-batch pauses per batch, each between 60 and 240 seconds
- **AND** there is one between-batch pause between 300 and 2700 seconds
- **AND** no extra occasional long breaks or shuffling are introduced

#### Scenario: Cache-only work
- **WHEN** all selected job pages are available in cache
- **THEN** the capture stage performs no normal within-batch or between-batch pacing pauses

#### Scenario: Mixed cached and uncached pages
- **WHEN** batches contain a mixture of cache hits and network misses, including cache-only batches between batches with network misses
- **THEN** cache hits cause no normal pacing pause
- **AND** within-batch pauses occur only between network fetches in the same batch
- **AND** a between-batch pause occurs before the next network-active batch, skipping cache-only batches

#### Scenario: Configured pacing ranges
- **WHEN** valid non-default per-fetch and between-batch delay ranges are supplied
- **THEN** each applicable random pause falls within its corresponding configured range

#### Scenario: No work or one job
- **WHEN** the invocation has no pending work or only one job to attempt
- **THEN** no normal pacing pause is performed

### Requirement: Handle rate limits without retrying the affected job
On HTTP 429, the capture stage SHALL preserve prior results, wait for a random duration within the configured positive fallback cooldown range, defaulting to 900-1800 seconds, or longer if required by a valid `Retry-After`, and continue with the next pending job when one remains. It SHALL return a rate-limit outcome without caching the response. The orchestrator SHALL mark the affected job `[e]` after the capture stage returns all outcomes.

#### Scenario: Rate limit without a server deadline
- **WHEN** LinkedIn returns HTTP 429 without a usable `Retry-After` and default settings are used
- **THEN** the capture stage waits between 900 and 1800 seconds before another request and returns a rate-limit outcome for that job
- **AND** after capture completes, the job becomes `[e]` and is not retried in that invocation

#### Scenario: Configured rate-limit cooldown
- **WHEN** LinkedIn returns HTTP 429 without a usable `Retry-After` and a valid non-default fallback cooldown range is configured
- **THEN** the capture stage waits for a random duration within that configured range before another request

#### Scenario: Longer server-requested cooldown
- **WHEN** LinkedIn returns HTTP 429 with a valid `Retry-After` requiring at least 2400 seconds
- **THEN** no subsequent request occurs before that deadline
- **AND** existing cached pages and saved job records remain intact

#### Scenario: Interruption before capture outcomes are returned
- **WHEN** an invocation is interrupted during a rate-limit cooldown before the capture stage returns its outcomes
- **THEN** the affected checklist entry remains pending and can be attempted in a later invocation
- **AND** already cached pages and saved job records remain intact

## ADDED Requirements

### Requirement: Validate parser pacing and throughput settings
The operation SHALL reject invalid pacing and throughput settings before fetching jobs or changing persistent parser state. Delay ranges SHALL use non-negative values with the minimum no greater than the maximum; the fallback HTTP 429 cooldown minimum SHALL be positive.

#### Scenario: Invalid delay range
- **WHEN** a pacing range has a negative value or its minimum exceeds its maximum
- **THEN** the operation reports a configuration error before making requests or changing files

#### Scenario: Invalid rate-limit fallback range
- **WHEN** the fallback HTTP 429 cooldown minimum is not positive or exceeds its maximum
- **THEN** the operation reports a configuration error before making requests or changing files

#### Scenario: Invalid job limit
- **WHEN** the configured per-run job limit is not positive
- **THEN** the operation reports a configuration error before making requests or changing files
