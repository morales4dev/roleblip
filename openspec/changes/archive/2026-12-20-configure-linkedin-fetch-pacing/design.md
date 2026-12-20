# Design

## Context

See `proposal.md` for motivation and the spec delta for the required behavior. The parser currently validates `batch_size` in `ParseOptions`, while the CLI also supplies its own batch-size default. The batch processor fixes the per-run limit at 100. The fetcher knows which pages are cache hits before it processes batches, but its normal pacing is currently based on every submitted URL and every original batch.

## Goals / Non-Goals

**Goals:**

- Provide one validated source for parser throughput and pacing defaults.
- Expose the settings through both `parse_jobs()` and the `parse-jobs` CLI.
- Keep current defaults and the maximum batch size of 10.
- Base normal pacing on network misses while preserving original offer batches.

**Non-Goals:**

- Add a configuration file or environment-variable interface.
- Change browser capture timeouts, response classification, retry policy, or persistence behavior.
- Change parser output formats or cache layout.

## Decisions

### Centralize parser settings and validation

Define `ParserSettings` in `roleblip.linkedin.settings` as the single validated configuration model. `ParseOptions` should compose that model with the input, output, and cache paths. The settings should have one set of defaults:

- `batch_size`: 10, constrained to 1-10.
- `max_jobs_per_run`: 100, positive.
- `url_delay_min_seconds` / `url_delay_max_seconds`: 60 / 240.
- `batch_delay_min_seconds` / `batch_delay_max_seconds`: 300 / 2700.
- `rate_limit_delay_min_seconds` / `rate_limit_delay_max_seconds`: 900 / 1800, with a positive minimum.

Validate all settings together before reading or changing persistent parser state or starting capture. For each range, require the minimum to be no greater than the maximum; normal pacing ranges may be zero to disable that wait. Keep the 429 fallback minimum positive so a rate-limit response cannot be configured to trigger an immediate next request. The server-provided `Retry-After` remains a floor by using the greater of it and the configured random cooldown.

### Expose the same settings through CLI and Python

Keep individual CLI flags for discoverability, and construct one `ParserSettings` instance from the supplied flag values. Omitted CLI values should use the model defaults. The Python API should accept the same settings through one `settings: ParserSettings | None` argument rather than a growing list of configuration keywords. Existing Python callers that pass `batch_size=` should migrate to `ParserSettings(batch_size=...)`; do not keep a second alias. Do not add a YAML file or environment-variable layer in this change.

### Pace network work within existing offer batches

Continue forming batches from the selected offers, with each batch containing at most the configured batch size. Use the already resolved cache misses to distinguish network work from local cache reuse:

- Within an original batch, apply the short delay only between network fetches in that batch.
- Treat batches with no network misses as empty for pacing.
- Apply the long delay before the next network-active batch, skipping cache-only batches.
- Do not add normal pacing before the first network fetch or after the final one.

Keep the HTTP 429 cooldown separate from normal pacing. If both a rate-limit cooldown and a normal pacing boundary apply before a later network fetch, retain the current additive behavior.

### Keep the attempt cap independently configurable

Use `max_jobs_per_run` when selecting pending jobs and marking the unselected remainder as skipped. Keep the per-batch upper bound of 10 as a fixed safety constraint; changing that bound is outside this change.

## Risks / Trade-offs

- **[Larger limits or shorter delays can increase LinkedIn request pressure]** → Preserve current conservative defaults, validate values, and document that operators are responsible for selecting suitable overrides.
- **[CLI and Python callers could receive different defaults if defaults are duplicated]** → Keep effective defaults in the validated settings model and have the CLI pass only explicitly supplied overrides.
- **[Cache-aware pacing changes run duration for mixed cached/network work]** → Add focused tests for all-cache, mixed-cache, cache-only intervening batches, and rate-limit cooldown interaction.

## Migration Plan

No persistent data or cache migration is required. Existing CLI and Python invocations that omit the new settings continue using current defaults. The parser runbook will document the new flags, Python arguments, defaults, and validation rules.
