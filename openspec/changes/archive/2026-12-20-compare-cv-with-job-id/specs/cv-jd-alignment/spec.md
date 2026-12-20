# Spec Delta

## MODIFIED Requirements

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
