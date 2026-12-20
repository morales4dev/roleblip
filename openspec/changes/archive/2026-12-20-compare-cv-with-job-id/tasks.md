# Tasks

## 1. CLI input resolution

- [x] 1.1 Add offline tests for the existing `--jd` path, successful `--job-id` lookup from the default and custom jobs files, and invalid or ambiguous records; verify invalid inputs do not start a model request with `cd backend && uv run --locked python -m pytest tests/unit/test_cli.py`.
- [x] 1.2 Implement mutually exclusive required JD source options, `--jobs-file` validation, repository-root default lookup, and clear input errors; verify the focused CLI tests pass with `cd backend && uv run --locked python -m pytest tests/unit/test_cli.py`.
- [x] 1.3 Update `backend/runbooks/comparator.md` with both CLI modes, the default collection path, custom file usage, and lookup failures; verify the documented flags match `cd backend && uv run --locked roleblip compare --help`.

## 2. Offline verification

- [x] 2.1 Run the offline backend unit suite and validate the OpenSpec change; verify `cd backend && uv run --locked python -m pytest` and `openspec validate compare-cv-with-job-id --type change` both pass. No live-provider or external-service integration tests are required on this machine.
