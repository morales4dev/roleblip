# LinkedIn Job Parsing Specification

## Purpose

Turn imported LinkedIn job checklists into validated job records through bounded, paced processing, while retaining fetched pages and completed records to avoid repeating expensive network work.

## Requirements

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

### Requirement: Select pending entries in reverse file order
The operation SHALL select only `[ ]` entries, from bottom to top without shuffling. It SHALL exclude `[x]`, `[X]`, `[e]`, and `[-]` from new extraction attempts and preserve unrelated checklist content.

#### Scenario: Mixed checklist states
- **WHEN** pending entries are interspersed with completed, failed, and skipped entries
- **THEN** only pending entries are selected, in reverse file order
- **AND** existing failed and skipped entries are not retried, even when cached HTML exists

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

### Requirement: Retain fetched pages before extraction
The capture stage SHALL resolve each eligible job's HTML from the cache or network and durably cache each newly retrieved page before returning its result. The operation SHALL begin parsing only after the capture stage has returned outcomes for the submitted URLs. A saved record SHALL take precedence over a cached page, and a cached page over a new fetch.

#### Scenario: Page is cached but no final record exists
- **WHEN** an eligible pending job has cached HTML but no saved job record
- **THEN** the capture stage returns a ready outcome without contacting LinkedIn
- **AND** after capture completes, the parser extracts from the local page
- **AND** that extraction counts as one job attempt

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

### Requirement: Report capture outcomes per job
The capture stage SHALL return a distinct ready or failed outcome for every submitted job URL, associating each outcome with its job, and SHALL continue after an individual capture failure. Before parsing or committing per-job state, the orchestrator SHALL verify that the complete ordered outcome job-ID list matches the submitted job-ID list.

#### Scenario: One capture fails in a batch
- **WHEN** one URL cannot be captured while other URLs in the submitted batch can be captured
- **THEN** the operation identifies the failed job, marks it `[e]`, and continues processing the other ready pages
- **AND** each newly retrieved ready page remains cached

#### Scenario: Outcome identity or order mismatch
- **WHEN** the returned outcome job IDs do not exactly match the submitted job IDs in order
- **THEN** the operation aborts before parsing or committing per-job records or checklist states

### Requirement: Produce structured job records
The output SHALL be a JSON array with one record per saved job ID. Each record SHALL contain `source_content` with `job_id`, `title`, `company`, `location`, `posted_time`, `applicants`, `criteria`, and `about_the_job`, and a sibling `metadata` object identifying the parser used for that content. It SHALL preserve the extraction behavior of the accepted parser, subject to separate acceptance validation.

#### Scenario: Accepted extraction
- **WHEN** a job is extracted and passes structural and semantic validation
- **THEN** its record contains the eight source fields under `source_content`
- **AND** its sibling `metadata` contains the identifier of the parser that produced the accepted content
- **AND** `criteria` is a string-to-string mapping, the job ID is a string, and unavailable optional text fields can be null
- **AND** no category, affinity, or other speculative enrichment is generated

#### Scenario: Existing record without metadata
- **WHEN** the operation loads a previously saved valid job record without `metadata`
- **THEN** it continues to accept and preserve that record without inventing parser provenance

### Requirement: Apply ordered parser fallback
The operation SHALL try the parser for expanded-description markup first and use the parser for top-card markup only when the first parser fails extraction or semantic validation.

#### Scenario: Expanded-description parser accepts the page
- **WHEN** the parser for expanded-description markup extracts content that passes semantic validation
- **THEN** the operation accepts that result without invoking the top-card parser

#### Scenario: Expanded-description parser fails extraction
- **WHEN** the parser for expanded-description markup raises an extraction error
- **THEN** the operation attempts extraction with the top-card parser

#### Scenario: Expanded-description parser fails semantic validation
- **WHEN** the parser for expanded-description markup returns content that fails semantic validation
- **THEN** the operation attempts extraction with the top-card parser

#### Scenario: Both parsers fail
- **WHEN** neither the expanded-description parser nor the top-card parser produces content that passes semantic validation
- **THEN** the job follows the existing failure behavior and no successful record is saved

### Requirement: Keep parser results isolated
The operation SHALL use the accepted result from exactly one parser and SHALL NOT combine or merge fields from different parser results.

#### Scenario: Top-card parser supplies the accepted result
- **WHEN** the expanded-description parser fails and the top-card parser produces content that passes semantic validation
- **THEN** every field in `source_content` comes from the top-card parser's result

### Requirement: Apply explicit semantic acceptance
After structural/type validation, the operation SHALL run a separate semantic validator returning OK or KO. It SHALL return OK only when `job_id`, `title`, `company`, and `about_the_job` all contain non-whitespace text. It SHALL accept only OK results for persistence as successful job records.

#### Scenario: All required content exists
- **WHEN** the four required fields contain non-whitespace text, even if location, posted time, applicants, or criteria are unavailable
- **THEN** the semantic result is OK
- **AND** the job can become `[x]` only after its successful record is durably saved

#### Scenario: Required content is missing or blank
- **WHEN** any required field is null, empty, or whitespace-only
- **THEN** the result is KO, the job becomes `[e]`, and cached job-page HTML is retained
- **AND** no new successful record is added for that job

#### Scenario: Failure before semantic validation
- **WHEN** fetching, extraction, or structural validation fails before there is a record suitable for semantic validation
- **THEN** the job becomes `[e]` with an explicit error report
- **AND** the operation does not fabricate a record to obtain an OK result

### Requirement: Persist success before marking completion
The operation SHALL durably save each accepted record before marking its checklist entry `[x]` or proceeding to another job. It SHALL preserve all previously saved records across batches and invocations, and SHALL NOT fetch or parse a job whose successful record is already saved.

#### Scenario: Interrupted between output and checklist writes
- **WHEN** an invocation restarts with a pending checklist entry whose successful job record is already saved
- **THEN** it reconciles the entry to `[x]` without fetching or parsing again
- **AND** this reconciliation does not count as a new attempt

#### Scenario: Later batch or invocation
- **WHEN** additional jobs are accepted after earlier records have been saved
- **THEN** the output retains earlier records and adds new job IDs without duplicates
- **AND** a later write never replaces the output with only the current batch

### Requirement: Fail safely on persistence problems
The operation SHALL stop and explicitly report unreadable, invalid, or unwritable persistent state rather than discard it or continue processing without durable progress. An interrupted replacement SHALL NOT truncate previously committed data. Recovery guarantees SHALL apply to durable writes, not to responses still only in memory.

#### Scenario: Output or cache cannot be saved
- **WHEN** saving a fetched page or an accepted record fails
- **THEN** the operation stops without processing another job or marking the affected entry `[x]`
- **AND** previously committed job records and cached pages are retained

#### Scenario: Checklist write fails after success is saved
- **WHEN** a checklist update fails after the job record has been committed
- **THEN** the operation stops and reports the failure
- **AND** restarting with the same stored state can reconcile the entry without fetching or parsing again

#### Scenario: Existing output is malformed
- **WHEN** the output file already exists but is not a valid job-record array
- **THEN** the operation reports the problem before fetching jobs
- **AND** it does not replace that file with an empty array or fresh results

### Requirement: Document independently callable operations
The backend README SHALL link to separate importer, parser, and comparator runbooks. Each runbook SHALL document CLI and Python-script invocation, prerequisites, inputs, outputs, and failures without implying that a global orchestration engine exists.

#### Scenario: Operator chooses an operation
- **WHEN** an operator follows a runbook link from the backend README
- **THEN** the linked document explains how to invoke that operation independently
- **AND** the parser runbook explains states, the OK/KO rule, pacing, rate limits, the attempt cap, cache configuration, recovery limits, and the absence of error retries
