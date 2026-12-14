# Tasks

## 1. Clarify model and tool orchestration guidance

- [x] 1.1 Update the Layer 2 orchestration guidance in `ai-specs/standards/python.md` to allow one direct LiteLLM request for self-contained work and require typed, registered `@function_tool`s with a bounded explicit loop only when model-directed tool actions are needed; verify the `assess` input/output, validation, failure, and no-history contracts remain clear.
- [x] 1.2 Validate `conditional-model-tool-orchestration` and `cv-jd-alignment-mvp` with `openspec validate <change> --type change`; verify both changes remain valid.
