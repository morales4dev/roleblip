# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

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
