# Tasks

## 1. Import diagnostics

- [x] 1.1 Add offline tests for diagnostics during pagination, successful messages, unsupported links, and fetch, save, and label failures; verify partial counters and the failing stage are accurate.
- [x] 1.2 Implement opt-in diagnostic events in the importer while retaining save-before-label behavior; verify the focused importer tests pass and diagnostic events omit message IDs, contents, URLs, and credentials.
- [x] 1.3 Add the import CLI `--debug` switch and document it in the backend runbook; verify CLI tests cover opt-in output, default behavior, and the documented help.

## 2. Integration verification

- [x] 2.1 Run the offline backend unit suite and validate this OpenSpec change; verify both pass.

## 3. Parser diagnostics

- [x] 3.1 Add offline tests covering text and HTML parts, accepted and duplicate links, each rejection category, and privacy; verify the tests fail without parser diagnostics.
- [x] 3.2 Implement opt-in parser counts using the existing URL validation checks; verify parser and importer tests pass and normal extraction remains unchanged.
- [x] 3.3 Document the parser diagnostic counts and rejection categories; verify CLI diagnostics expose them only with `--debug`.
- [x] 3.4 Run the offline backend unit suite and validate this OpenSpec change; verify both pass.
