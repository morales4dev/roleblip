# Proposal

## Why

The Python agent standards require type hints on public functions but do not require docstrings, leaving public functions and classes without a clear contract. A concise docstring convention will make the agentic OS explicit about documenting operations, results, and errors without burdening private implementation details.

## What Changes

- Require docstrings on every public Python function, method, and class.
- Define concise documentation expectations: describe the operation and relevant results or errors; explain when public exceptions are raised; allow a brief description for simple data classes.
- Clarify that private names beginning with `_` do not require docstrings unless their behavior is non-obvious.
- Apply the rule to the existing application source under `backend/src/roleblip/`, adding docstrings wherever public functions, methods, or classes currently lack them.

## Capabilities

### New Capabilities

None. This is an agentic OS and documentation-quality change, not product behavior.

### Modified Capabilities

None. Set `skip_specs: true`; do not create product specs.

## Impact

- Update `ai-specs/standards/python.md` with the public-docstring convention.
- Audit and document the public API in `backend/src/roleblip/`; exclude tests and documentation from this code task.
- No runtime behavior, dependency, or product API changes.

## Non-goals

- Requiring docstrings on every private helper.
- Introducing a docstring linter, CI workflow, or new development dependency.
- Rewriting existing documentation unrelated to this convention.
