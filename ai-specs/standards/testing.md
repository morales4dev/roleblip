# Testing

## Layer 1

- TDD: failing test before production code when the work is testable.
- Tests use AAA (Arrange, Act, Assert). Keep unit, integration, and e2e categories separate.
- Mock I/O (network, filesystem, clocks) in units. Do not hit live services in unit tests.

## Layer 2 — RoleBlip

- Pytest units live under `backend/tests/unit/`; run from `backend/` with `uv run --locked python -m pytest`.
- Keep unit tests offline. Mock LiteLLM model calls and external I/O; do not require provider credentials or a proxy process.
- Test configured model routing, `@function_tool` dispatch, argument validation, provider failures, and the bounded loop with mocked model calls.
- Keep tests and development dependencies in the `dev` group in `backend/pyproject.toml`; `backend/uv.lock` is the authoritative resolution.
- Test the one-shot caller contract: one English question per invocation, internal tool iterations, one English final response, clarification/unsupported/failure outcomes without waiting for another input, and no reuse of a prior question or response.
- Live provider/model calls are optional smoke tests only when provider credentials are configured.
