# Tasks

## 1. Local CLI inputs

- [x] 1.1 Add offline tests for CLI arguments and local `.txt`/`.md` input validation, including missing, unreadable, empty, and unsupported files; verify the focused tests fail before implementation and do not call the model provider.
- [x] 1.2 Implement `roleblip compare --cv <path.txt> --jd <path.md>` with UTF-8 input validation and explicit errors; update `backend/README.md` with the manual JD copy/paste and CV text-export workflow, and verify the focused tests and `uv run --locked roleblip compare --help`.

## 2. Evidence-based one-request comparison

- [x] 2.1 Add offline tests for required/preferred criteria, match/partial/not-evidenced statuses, CV excerpt validation, one provider request, and provider or response failures; verify the new tests fail before implementation.
- [x] 2.2 Implement the structured comparison request and Markdown renderer with no retry or tool loop; document provider transmission, token use, and no content logging in `backend/README.md`, and verify the focused tests pass with mocked provider responses.

## 3. Integration verification

- [x] 3.1 Run the complete offline backend unit suite and validate the change with `openspec validate cv-jd-alignment-mvp --type change`; verify both commands succeed without provider credentials or network access.
