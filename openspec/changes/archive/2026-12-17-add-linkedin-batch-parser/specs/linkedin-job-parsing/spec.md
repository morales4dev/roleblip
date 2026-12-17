# LinkedIn Job Parsing Specification Delta

## Purpose

Turn imported LinkedIn job checklists into validated job records through bounded, paced processing, while retaining fetched pages and completed records to avoid repeating expensive network work.

## ADDED Requirements

### Requirement: Accept importer output
The operation SHALL accept a Markdown checklist through `--input` and a JSON destination through `--output`. It SHALL expose the same processing behavior to Python scripts without executing requests merely on import.

#### Scenario: Checklist produced by the importer
- **WHEN** the input contains entries in the form `- [ ] <URL>` produced by the importer
- **THEN** the operation reads those links directly without requiring an intermediate conversion

#### Scenario: Script invocation
- **WHEN** a Python script imports the operation
- **THEN** no fetching, processing, or sleeping occurs until the script explicitly invokes it
- **AND** invocation supports the same input, output, cache, and batch-size configuration as the CLI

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
The operation SHALL pass ordered lists of URLs to the parser in configurable batches, defaulting to 10 and never exceeding 10. It SHALL attempt at most 100 jobs per invocation, counting successes and failures. On reaching that limit it SHALL mark remaining pending entries from that invocation `[-]`.

#### Scenario: More than one hundred pending jobs
- **WHEN** the invocation has 125 pending jobs and the default batch size
- **THEN** it attempts the bottommost 100 in ten batches of at most ten
- **AND** both successful and failed attempts count toward 100
- **AND** the other 25 pending entries become `[-]`, without changing existing completed or failed entries

#### Scenario: Partial final batch
- **WHEN** 13 jobs require attempts with the default batch size
- **THEN** the parser receives batches of ten and three in that order

#### Scenario: Invalid batch size
- **WHEN** a batch size outside the range 1 through 10 is supplied
- **THEN** the operation reports a configuration error before making requests or changing files

### Requirement: Apply two levels of pacing
The parser SHALL process each batch sequentially with a random 1-4-minute pause between consecutive URLs. The batch processor SHALL apply a separate random 5-45-minute pause between batches. Normal pacing SHALL NOT add a pause after the final URL of a batch or after the final batch.

#### Scenario: Two full batches
- **WHEN** two batches of ten URLs are processed
- **THEN** there are nine within-batch pauses per batch, each between 60 and 240 seconds
- **AND** there is one between-batch pause between 300 and 2700 seconds
- **AND** no extra occasional long breaks or shuffling are introduced

#### Scenario: No work or one job
- **WHEN** the invocation has no pending work or only one job to attempt
- **THEN** no normal within-batch or between-batch pause is performed

### Requirement: Handle rate limits without retrying the affected job
On HTTP 429 the operation SHALL mark the attempted job `[e]`, preserve prior results, wait a random 15-30 minutes or longer if required by a valid `Retry-After`, and continue with the next pending job when one remains. It SHALL NOT retry that job in the invocation or treat the response as a cached job page.

#### Scenario: Rate limit without a server deadline
- **WHEN** LinkedIn returns HTTP 429 without a usable `Retry-After`
- **THEN** the job becomes `[e]` and the operation waits between 900 and 1800 seconds
- **AND** the next eligible job, if any, is attempted without retrying the failed one

#### Scenario: Longer server-requested cooldown
- **WHEN** LinkedIn returns HTTP 429 with a valid `Retry-After` requiring at least 2400 seconds
- **THEN** no subsequent request occurs before that deadline
- **AND** existing cached pages and saved job records remain intact

### Requirement: Retain fetched pages before extraction
The operation SHALL durably cache fetched job-page HTML before extraction, in one file per job ID within a configurable folder defaulting to `datasets/cache`. It SHALL retain that page on extraction or semantic-validation failure. A saved record SHALL take precedence over a cached page, and a cached page over a new fetch.

#### Scenario: Page is cached but no final record exists
- **WHEN** an eligible pending job has cached HTML but no saved job record
- **THEN** the parser extracts from the local page without contacting LinkedIn
- **AND** that extraction counts as one job attempt

#### Scenario: Markup no longer matches the extractor
- **WHEN** fetched job-page HTML is saved but the extractor cannot produce an accepted record
- **THEN** the job becomes `[e]` and the HTML remains available for future local investigation or processing
- **AND** this invocation does not retry the job

#### Scenario: Error response instead of a job
- **WHEN** fetching fails or the response is identified as a rate-limit, login, or other error page
- **THEN** the job becomes `[e]` and no successful job record is produced
- **AND** the response is not treated as a successfully retrieved job description

### Requirement: Produce structured job records
The output SHALL be a JSON array with one record per saved job ID. Each record SHALL contain `source_content` with `job_id`, `title`, `company`, `location`, `posted_time`, `applicants`, `criteria`, and `about_the_job`. It SHALL preserve the extraction behavior of the working single-job spike, subject to separate acceptance validation.

#### Scenario: Accepted extraction
- **WHEN** a job is extracted and passes structural and semantic validation
- **THEN** its record contains the eight source fields under `source_content`
- **AND** `criteria` is a string-to-string mapping, the job ID is a string, and unavailable optional text fields can be null
- **AND** no category, affinity, or other speculative enrichment is generated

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
