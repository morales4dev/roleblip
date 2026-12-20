# Tasks

## 1. Parser settings and public interfaces

- [x] 1.1 Centralize parser throughput and pacing defaults in validated settings, preserving the current defaults and batch-size range; verify unit tests cover valid defaults, bounds, and invalid delay ranges.
- [x] 1.2 Expose the settings through `parse_jobs()` and `parse-jobs` CLI, including the configurable per-run job limit; verify API and CLI tests cover explicit overrides, defaults, and skipped jobs beyond the configured limit.
- [x] 1.3 Update the parser runbook with the CLI flags, Python arguments, defaults, and validation rules; verify documented option names and defaults match CLI help and the Python API.

## 2. Cache-aware network pacing

- [x] 2.1 Apply configurable normal pacing only between network fetches, skip cache-only batches, and configure the HTTP 429 fallback cooldown while preserving `Retry-After` behavior; verify fetcher tests cover all-cache, mixed-cache, active-batch boundaries, and additive rate-limit cooldowns.
- [x] 2.2 Document cache-aware pacing and configurable normal and rate-limit cooldown ranges in the parser runbook; verify the documented behavior matches the spec scenarios.
- [x] 2.3 Run the focused LinkedIn parser unit tests and strict OpenSpec validation; verify both complete successfully.
