# LinkedIn Alert Import Specification Delta

## MODIFIED Requirements

### Requirement: Maintain a deduplicated local checklist
The utility SHALL save each newly discovered job as an unchecked Markdown checklist entry in a local file and deduplicate jobs by LinkedIn job ID. It SHALL recognize and preserve pending `[ ]`, completed `[x]` or `[X]`, failed `[e]`, and skipped `[-]` states without resetting parser progress.

#### Scenario: Job is new
- **WHEN** an extracted job ID is absent from the checklist
- **THEN** the utility saves its complete URL in a new `- [ ]` entry

#### Scenario: Existing job appears again
- **WHEN** an extracted job ID already exists in the checklist, even with different tracking parameters
- **THEN** the utility does not add another entry and preserves the existing URL and checkbox state

#### Scenario: Duplicate links occur within an alert
- **WHEN** an alert contains multiple links for the same job ID
- **THEN** the checklist contains only one new entry for that job ID

#### Scenario: Parser has marked a job as failed or skipped
- **WHEN** an imported alert refers to an existing job marked `[e]` or `[-]`
- **THEN** the utility recognizes that job as already present without rejecting the checklist
- **AND** it preserves the original state and URL rather than making the job pending again

#### Scenario: Completed entry uses uppercase checked state
- **WHEN** an existing job uses `[X]` rather than `[x]`
- **THEN** the utility continues to recognize and preserve that completed entry
