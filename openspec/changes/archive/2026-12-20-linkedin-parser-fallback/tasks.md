# Tasks

## 1. Parser implementations and fallback

- [x] 1.1 Extract the expanded-description and top-card HTML extraction logic into `ExpandableDescriptionJobParserV1` and `TopCardJobParserV1`, define the parser ID enum and explicit class registry with that primary/fallback order, and verify each ID resolves to its intended implementation.
- [x] 1.2 Add ordered primary-then-fallback handling to the shared parse flow and offline tests for primary success, extraction failure, semantic failure, both parsers failing, and no field merging; verify the cases and fixtures cover those outcomes (test execution is deferred per Workflow follow-up).

## 2. Parser provenance and documentation

- [x] 2.1 Add typed sibling metadata to `JobDescription` and attach the selected parser ID to each newly accepted record; add tests for new-record provenance, old records without metadata, and preservation of other extra fields; verify those cases are covered (test execution is deferred per Workflow follow-up).
- [x] 2.2 Update the parser runbook's output example and extraction description for ordered fallback, no field merging, and sibling parser metadata; verify the example matches the serialized model shape and documented invocation remains unchanged.

## 3. Change validation

- [x] 3.1 Validate the change with `openspec validate linkedin-parser-fallback --type change` and confirm it passes.

## Workflow follow-up

- Automated pytest execution is unavailable on this machine. Add the tests during apply, but do not require running targeted or combined pytest suites before applying or archiving this change; clearly report that the tests were not run.
- Archive only after the required explicit user approval; test execution is not a prerequisite for archival in this workflow.
