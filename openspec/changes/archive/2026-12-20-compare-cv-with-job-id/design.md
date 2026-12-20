# Design

## Context

See [proposal.md](./proposal.md) for the motivation and [the spec delta](./specs/cv-jd-alignment/spec.md) for the user-visible contract. The `compare` CLI currently reads the CV and Markdown JD in `roleblip/cli.py`, then passes both strings to `compare_texts`; parsed jobs are stored as a JSON array with `source_content.job_id` and `source_content.about_the_job`.

## Goals / Non-Goals

**Goals:**
- Resolve both supported JD sources to text before starting the existing comparison.
- Keep stored-job lookup local and read-only, with deterministic defaults and a caller-supplied collection path for tests or alternate datasets.
- Fail before the model request when the source selection or stored collection is unusable.

**Non-Goals:**
- Change `compare_texts`, the model prompt, report format, or provider request behavior.
- Reuse the parser's write-oriented job store as a new comparison persistence layer.

## Decisions

1. **Keep source selection at the CLI boundary.** Make `--jd` and `--job-id` mutually exclusive, with one required. Add `--jobs-file` as an optional path used only with `--job-id`; otherwise resolve `datasets/jobs.json` from the repository root, not the caller's working directory. This keeps the existing file invocation intact and makes the ID lookup deterministic. An alternative was to change `compare_texts` to accept paths or records, but that would mix input resolution with the text-only comparison API and alter its existing Python callers.

2. **Resolve a job ID to the existing text-based comparison input.** Read the collection as a JSON array, validate its job records with the existing `JobDescription` model, and select by exact `source_content.job_id` equality. Require one matching record and non-blank `source_content.about_the_job`; then pass that description through the same local input validation and into `compare_texts`. Do not instantiate `JobStore`: its responsibility includes parser persistence/cache invariants that are not needed for this read-only lookup. A malformed or unreadable file, absent or duplicate matching ID, or missing/blank description becomes an `InputError`; no provider call follows.

3. **Keep failure and privacy behavior consistent.** Report input failures through the existing CLI input-error path (exit status 2), before `asyncio.run` or model invocation. Do not log or persist the CV or resolved JD text. Preserve the existing single-request comparison path after successful input resolution.

4. **Update the operator runbook, not the Python API.** Extend `backend/runbooks/comparator.md` with the ID and custom-file command examples, default path, and lookup errors. The Python `compare_texts(cv_text, jd_text)` API continues to accept strings; callers that already selected a record remain supported.

## Risks / Trade-offs

- **A malformed record in the collection can prevent ID lookup if collection validation is strict.** → Validate the array and typed records before selecting, report a clear input error, and leave the file untouched; this matches the parser store's fail-safe treatment of invalid saved state.
- **Duplicate IDs could select the wrong description.** → Require exactly one match and fail on ambiguity rather than choosing the first.
- **The default collection path could vary with the working directory.** → Anchor it to the repository root and keep `--jobs-file` available for alternate locations.

## Migration Plan

No persisted data migration is needed. Update the comparator runbook and add offline CLI tests; existing `--jd` invocations and the text-based Python API remain unchanged. Rollback is limited to removing the alternative source and its tests/documentation.
