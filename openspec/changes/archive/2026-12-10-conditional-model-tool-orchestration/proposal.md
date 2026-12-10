# Proposal

## Why

The Python standard currently prescribes a bounded `@function_tool` loop for the MVP caller, even when a request needs no model-directed tool action. That makes a simple one-shot comparison's implementation ambiguous and can introduce unnecessary model iterations.

## What Changes

- Clarify `ai-specs/standards/python.md` so a single-shot task with no needed model-directed tool action may use one direct LiteLLM request.
- Keep typed, registered `@function_tool`s and a bounded explicit loop for requests that genuinely need model-directed tool actions.
- Preserve the one-invocation input/output contract, provider configuration, failure handling, and offline testing requirements.

## Capabilities

### New Capabilities

None. This is an Agent OS guidance change; `.openspec.yaml` sets `skip_specs: true`.

### Modified Capabilities

None.

## Impact

- `ai-specs/standards/python.md` only.
- No product code, runtime behavior, dependency, or product specification changes.

## Non-goals

- Changing the product contract or adding a new caller.
- Removing the function-tool adapter or changing its supported behavior.
- Editing the constitution, product specs, application code, or tests.
