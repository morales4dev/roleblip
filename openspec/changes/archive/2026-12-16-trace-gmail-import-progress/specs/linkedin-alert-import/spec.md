## ADDED Requirements

### Requirement: Diagnose import progress
The utility SHALL offer opt-in diagnostics that report import progress and the failing operation, including partial progress on failure. Diagnostics SHALL NOT disclose raw email contents, message identifiers, job URLs, or credentials.

#### Scenario: Diagnostics show message outcomes
- **WHEN** diagnostics are enabled during an import
- **THEN** they report counts of listed message IDs, fetched messages, messages with supported links, newly saved jobs, and labeled messages, along with relevant processing stages

#### Scenario: A Gmail request fails
- **WHEN** a Gmail request fails with diagnostics enabled
- **THEN** diagnostics identify the failing operation and report the counts accumulated before the failure

#### Scenario: A message has no supported links
- **WHEN** a fetched alert has no supported job links and diagnostics are enabled
- **THEN** diagnostics report this outcome without exposing the message contents or URLs

#### Scenario: Parser examines an alert
- **WHEN** diagnostics are enabled and the parser examines a fetched alert
- **THEN** diagnostics report counts of examined plain-text and HTML parts, candidate links, accepted links, unique jobs, and candidates rejected by reason category
- **AND** diagnostics do not include message contents, link values, message identifiers, or credentials

#### Scenario: Diagnostics are not enabled
- **WHEN** an import runs without diagnostics enabled
- **THEN** it retains the existing output and import behavior
