# Proposal

## Why

LinkedIn parsing currently applies its pacing delays regardless of whether a page is fetched from the network or reused from cache, and several throughput and cooldown limits are fixed in code. Making the operational settings configurable will avoid unnecessary waits for cache-only work and let operators tune network pacing without changing code, while preserving safe defaults.

## What Changes

- Make parser batch size, per-run job limit, between-network-fetch delay range, between-active-batch delay range, and fallback HTTP 429 cooldown range configurable through the CLI and Python API.
- Preserve current defaults and the current batch-size bounds.
- Apply normal pacing only to network fetches: no delay for cache hits or cache-only batches; use the longer delay between consecutive batches that contain network misses.
- Continue honoring a valid HTTP `Retry-After` value as a minimum rate-limit cooldown.
- Validate settings and document their defaults, constraints, and use.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `linkedin-job-parsing`: make throughput and pacing settings configurable, and scope normal delays to batches and offers that require network fetches.

## Impact

- `backend/src/roleblip/linkedin/page_fetcher.py` and `backend/src/roleblip/linkedin/batch_processor.py`
- `backend/src/roleblip/cli.py` and the public `parse_jobs()` Python API
- LinkedIn parser unit tests and `backend/runbooks/parser.md`
- `openspec/specs/linkedin-job-parsing/spec.md`

## Non-goals

- Making browser startup, navigation, or rendering timeouts configurable.
- Changing LinkedIn response classification, retry behavior, cache policy, or parser acceptance rules.
- Raising the existing maximum batch size or removing the per-run job limit.
