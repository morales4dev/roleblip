# Tasks

## 1. Agentic OS standard

- [x] 1.1 Add the public-function, public-method, and public-class docstring rule to `ai-specs/standards/python.md`; verify it states the one-sentence guidance for operations, relevant results/errors, exceptions, simple data classes, and private-name exception.

## 2. Apply the rule to application source

- [x] 2.1 As the final task, audit `backend/src/roleblip/` and add a concise docstring to every public function, method, or class that lacks one; exclude tests and documentation, and verify no in-scope public declaration remains undocumented, the offline backend unit suite passes, and `openspec validate require-public-api-docstrings --type change --strict` succeeds.
