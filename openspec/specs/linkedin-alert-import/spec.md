# LinkedIn Alert Import Specification

## Purpose

Collect LinkedIn job links from Gmail alerts into a local checklist for later processing without duplicating vacancies or losing review progress.

## Requirements

### Requirement: Authorize local Gmail access
The utility SHALL use Google OAuth to obtain access to the user's Gmail account and persist refresh credentials in a Git-ignored local dotfile for subsequent runs. It SHALL restrict access to the credential file to the current user.

#### Scenario: First authorization
- **WHEN** no usable credentials exist and the user grants the requested Gmail permissions through Google
- **THEN** the utility saves the credentials locally and uses them to access Gmail

#### Scenario: Subsequent authorization
- **WHEN** usable refresh credentials exist
- **THEN** the utility reuses them to obtain access without requiring another interactive sign-in

#### Scenario: Authorization fails or is revoked
- **WHEN** authorization or token refresh fails
- **THEN** the utility reports the failure and does not report a successful import

### Requirement: Select unprocessed alerts
The utility SHALL select individual Gmail messages from `jobalerts-noreply@linkedin.com` that lack its processed label. It SHALL NOT archive, delete, or mark unrelated messages.

#### Scenario: Matching alert has not been processed
- **WHEN** a message from the alert sender lacks the processed label
- **THEN** the utility considers that message for import

#### Scenario: Alert already has the processed label
- **WHEN** a message from the alert sender has the processed label
- **THEN** the utility skips that message

### Requirement: Extract complete vacancy links
The utility SHALL extract each LinkedIn job-view URL and numeric job ID from a selected message, retaining the complete URL including its path and query parameters.

#### Scenario: Alert contains multiple jobs
- **WHEN** an alert contains multiple supported LinkedIn job-view links with tracking parameters
- **THEN** the utility extracts each complete link and its job ID

#### Scenario: Alert yields no supported job links
- **WHEN** the utility cannot extract any supported job link from a selected message
- **THEN** it reports the message as unprocessed and does not add the processed label

### Requirement: Maintain a deduplicated local checklist
The utility SHALL save each newly discovered job as an unchecked Markdown checklist entry in a local file and deduplicate jobs by LinkedIn job ID.

#### Scenario: Job is new
- **WHEN** an extracted job ID is absent from the checklist
- **THEN** the utility saves its complete URL in a new `- [ ]` entry

#### Scenario: Existing job appears again
- **WHEN** an extracted job ID already exists in the checklist, even with different tracking parameters
- **THEN** the utility does not add another entry and preserves the existing URL and checkbox state

#### Scenario: Duplicate links occur within an alert
- **WHEN** an alert contains multiple links for the same job ID
- **THEN** the checklist contains only one new entry for that job ID

### Requirement: Label only after successful storage
The utility SHALL apply its processed label to a message only after every job extracted from that message is already present in the checklist or has been saved successfully.

#### Scenario: Storage fails
- **WHEN** saving an alert's jobs fails
- **THEN** the utility reports the error and does not label that alert as processed

#### Scenario: Labeling fails after saving
- **WHEN** the jobs are saved but Gmail labeling fails
- **THEN** the utility reports the error and a later retry does not duplicate jobs or change existing checkbox states

#### Scenario: All extracted jobs are already present
- **WHEN** all extracted job IDs are already in the checklist
- **THEN** the utility can label the message as processed without changing existing entries

### Requirement: Protect imported data and credentials
The utility SHALL NOT send email contents, extracted links, or OAuth credentials to a model provider and SHALL NOT log credential values or raw email contents.

#### Scenario: Import runs
- **WHEN** the utility imports Gmail alerts
- **THEN** it communicates with Gmail for authentication and mailbox operations without making a model request
