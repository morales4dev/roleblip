# Design

## Context

See `proposal.md` for motivation. `ai-specs/standards/python.md` currently requires type hints on public functions but has no corresponding docstring convention. The recently added Gmail package exposes public functions and data/error classes without docstrings; the CLI and comparison package already document their public API. The implementation audit is limited to application source under `backend/src/roleblip/`, not tests or documentation.

## Goals / Non-Goals

**Goals:**

- Put the convention in the generic Python standards so it applies across RoleBlip Python code.
- Describe what concise docstrings must communicate for functions, methods, data classes, and exceptions.
- Audit the application's existing public API and bring any undocumented functions, methods, or classes into compliance in the same change.

**Non-Goals:**

- Add a docstring linter, CI check, or dependency.
- Require documentation for every private helper.
- Change runtime behavior or product specifications.

## Decisions

### Put the rule in the Python standard

Add a short, explicit rule under Layer 1 of `ai-specs/standards/python.md`. This is the shared Python convention source already referenced by the agent constitution, and is more appropriate than duplicating detailed requirements in `AGENTS.md`.

The rule will define public names as functions, methods, and classes whose identifiers do not start with `_`. Each must have a concise docstring. A sentence should describe a function or method's operation and, where relevant, its result, side effects, or raised errors. A simple data class may use a brief description of the value it represents; an exception class should say when it is raised. Private names do not need docstrings unless their behavior is non-obvious.

### Apply the rule to existing application source

Review all public declarations under `backend/src/roleblip/` and add docstrings wherever they are missing. Include the Gmail functions and classes already identified, but also check the CLI, comparison package, and any other application source in scope rather than assuming the earlier review remains exhaustive. Exclude tests and documentation. Do not add docstrings to private helpers unless their behavior is non-obvious.

### Validate with review and existing tests

Review public declarations in the affected package for docstrings, then run the offline backend unit suite and strict OpenSpec change validation. Do not introduce automated enforcement in this change; the requirement is an agentic OS convention, not a new build tool.

## Risks / Trade-offs

- [The term “public” could be interpreted inconsistently] → Define it using leading underscores and explicitly include public methods.
- [A docstring rule can encourage verbose boilerplate] → State that one concise sentence is sufficient and scope its content to relevant outcomes and errors.
- [The convention is not mechanically enforced] → Keep it explicit in the standard and include docstring review in implementation verification; automated linting remains a separate decision.

## Migration Plan

Update the Python standard and the affected Gmail docstrings in one small OS-only change. There is no runtime migration or rollback requirement; reverting the documentation edits restores the prior convention.
