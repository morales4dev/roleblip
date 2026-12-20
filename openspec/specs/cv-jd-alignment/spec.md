# CV-to-JD Alignment Specification

## Purpose

Compare one job description with a user's CV and show where the CV provides evidence for the role's requirements without presenting unsupported claims as facts.

## Requirements

### Requirement: Local comparison inputs
The CLI SHALL accept one UTF-8 plain-text CV file and either one UTF-8 Markdown job description file or one job ID for a single comparison invocation. For a job ID, it SHALL read the repository's `datasets/jobs.json` by default or the file supplied with `--jobs-file`, and use the matching record's `source_content.about_the_job`. The CLI SHALL require exactly one job-description source.

#### Scenario: Valid local files
- **WHEN** the user invokes a comparison with readable, non-empty CV and job-description files
- **THEN** the system uses those two files as the inputs for that invocation

#### Scenario: Valid stored job ID
- **WHEN** the user invokes a comparison with a valid CV and a job ID that uniquely matches `source_content.job_id` in the default jobs file
- **THEN** the system uses the matching record's non-empty `source_content.about_the_job` as the job-description text

#### Scenario: Custom jobs file
- **WHEN** the user supplies `--job-id` and a readable jobs JSON array with `--jobs-file`, containing one matching record with a non-empty `source_content.about_the_job`
- **THEN** the system uses that record's description and does not read the default jobs file

#### Scenario: Invalid local file
- **WHEN** either local file is missing, unreadable, empty, or not in the supported format
- **THEN** the system reports an input error and does not request a comparison from the model provider

#### Scenario: Invalid job ID source
- **WHEN** the user provides neither job-description source, both `--jd` and `--job-id`, or `--jobs-file` without `--job-id`
- **THEN** the system reports an input error and does not request a comparison from the model provider

#### Scenario: Stored job ID cannot resolve to one usable description
- **WHEN** the jobs file is unreadable or invalid, the ID is absent or matches more than one record, or its matching record has a missing or blank `about_the_job`
- **THEN** the system reports an input error and does not request a comparison from the model provider

### Requirement: Evidence-based requirement comparison
The report SHALL identify required and preferred job criteria, assign each criterion a match, partial match, or not evidenced status, and cite CV evidence for matches and partial matches.

#### Scenario: Criteria have supporting CV evidence
- **WHEN** the job description contains required and preferred criteria supported by the CV
- **THEN** the report separates the criteria by type, assigns an appropriate status, and gives relevant evidence from the CV

#### Scenario: A criterion has no CV evidence
- **WHEN** a job criterion has no supporting evidence in the supplied CV
- **THEN** the report marks it as not evidenced and does not claim that the user lacks that skill or experience

### Requirement: Bounded Markdown comparison
For valid inputs, the system SHALL make one comparison request to the configured model provider and print one English Markdown report to standard output without a numeric fit score or repeated model/tool iterations.

#### Scenario: Comparison succeeds
- **WHEN** the configured provider returns a valid comparison for the supplied files
- **THEN** the system prints one Markdown report and retains no interaction history

#### Scenario: Provider or response failure
- **WHEN** the provider fails or its response cannot be validated
- **THEN** the system reports the failure and does not print a success-shaped comparison

### Requirement: Protect comparison inputs
The system SHALL send the CV and job-description contents only to the configured provider for the single comparison request and SHALL NOT persist or log their raw contents.

#### Scenario: Comparison completes
- **WHEN** the user runs a comparison with valid files
- **THEN** the files remain the user's local inputs, their contents are not written to application logs or comparison history, and the configured provider receives them for that request
