# Design

## Context

See proposal.md for the motivation. The current Python standard already requires direct LiteLLM calls, explicit Python orchestration, typed `@function_tool`s, and bounded loops, but its wording can imply that every caller must use the tool loop.

## Goals / Non-Goals

**Goals:**
- Make direct single-request analysis an explicit, supported path when all required inputs are already available.
- Keep registered tool dispatch, validation, failure propagation, and bounded iterations for work that needs model-directed tool actions.
- Leave the product contract, CLI, runtime code, and constitution unchanged.

**Non-Goals:**
- Replacing the existing tool adapter or changing its limits.
- Allowing unbounded calls, implicit tool access, or retained conversation state.

## Decisions

1. **Make tool orchestration conditional on need.** Update only the Layer 2 orchestration guidance in `ai-specs/standards/python.md`. State that self-contained single-shot analysis may make one direct LiteLLM request; define model-directed tool actions as the reason to use typed `@function_tool`s and the bounded explicit loop. This is clearer than an undefined “if needed” and permits the CV/JD comparison to use one request because both source documents are already supplied.

2. **Preserve the caller contract.** Keep `assess` as the one-invocation caller: one CV and one JD produce one comparison, with no history. It may use the direct path when no model-directed action is required, and the bounded tool path when such actions are required. Both paths use the configured provider and preserve explicit processing-failure outcomes.

3. **Keep the change documentation-only.** Do not edit `ai-specs/AGENTS.md`, product code, product specs, dependencies, or tests. The constitution already states the input/output and no-history contract; this change clarifies only the Python implementation guidance.

## Risks / Trade-offs

- **“Tool needed” could be interpreted inconsistently.** Mitigate by tying tool use to a model-directed action that cannot be completed from the invocation's supplied inputs and local processing.
- **Callers may choose the direct path too readily.** The updated standard still requires the bounded registered-tool path when model-directed tool actions are necessary and retains its validation and failure-propagation rules.

## Migration Plan

No runtime migration is required. Update the standard, validate the OS-only change, and confirm the CV/JD change's direct-request design fits the clarified guidance. Rollback is limited to reverting the standard wording.
