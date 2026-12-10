# Proposal

## Why

RoleBlip's first useful outcome is a trustworthy comparison between one job description and one CV. The README describes CV-to-JD alignment, but the backend is currently a skeleton, so there is no repeatable way to assess a role against CV evidence.

## What Changes

- Add a one-invocation comparison that reads a CV exported as plain text and a job description saved as Markdown.
- Return an English Markdown comparison that separates required and preferred criteria, shows relevant CV evidence, and marks each criterion as a match, partial match, or not evidenced.
- Use one bounded model request for comparison. Reading and saving the input files is local; the comparison itself uses the configured model provider.
- Reuse relevant analysis patterns from public job-search skills without adding or vendoring their full instruction files.
- Keep input capture manual for this MVP: copy the job-description text into a Markdown file.

## Capabilities

### New Capabilities

- `cv-jd-alignment`: Compare one CV with one job description and return a transparent, evidence-based alignment report.

### Modified Capabilities

None.

## Impact

- Backend CLI and agent core under `backend/src/roleblip/`.
- Offline unit tests under `backend/tests/unit/`.
- Backend operator documentation in `backend/README.md`.
- Uses the configured LiteLLM provider for the comparison; no new model provider or database is introduced.

## Non-goals

- Fetching or scraping LinkedIn or other job sites.
- Parsing PDF or DOCX files directly; the input CV is plain text.
- Rewriting or tailoring the CV, generating cover letters, or predicting interview questions.
- Numeric match scores, application recommendations, HTML reports, inbox ingestion, or radar visualization.
- Persisting prior comparisons or building a UI.
