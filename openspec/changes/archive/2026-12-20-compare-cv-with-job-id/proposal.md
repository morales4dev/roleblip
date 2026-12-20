# Proposal

## Why

The comparator currently requires a separate Markdown file for every job description, even though parsed LinkedIn jobs are already stored locally. Allowing a comparison to select a stored job by ID will make those saved descriptions directly usable while preserving the existing file-based workflow.

## What Changes

- Keep the existing `--jd` Markdown path option and add `--job-id` as an alternative source for the job description; require exactly one of them for each comparison.
- Resolve `--job-id` against `source_content.job_id` in the repository's `datasets/jobs.json` by default, with an optional `--jobs-file` override.
- Use the matched record's `source_content.about_the_job` as the comparison text. Report invalid, missing, ambiguous, or empty job data as an input error before calling the model provider.
- Preserve the existing CV input, comparison/report behavior, and file-based invocation.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `cv-jd-alignment`: Accept either a local Markdown job-description file or a job ID resolved from the stored LinkedIn jobs collection.

## Impact

- CLI argument parsing and local input resolution in `backend/src/roleblip/cli.py`.
- Offline unit coverage in `backend/tests/unit/test_cli.py`.
- The existing `cv-jd-alignment` product contract. No provider, dependency, or persisted-data format changes are expected.

## Non-goals

- Changing how job pages are fetched, parsed, or stored.
- Comparing multiple jobs in one invocation or changing comparison output, provider behavior, or model prompting.
- Modifying or enriching `datasets/jobs.json` during comparison.
