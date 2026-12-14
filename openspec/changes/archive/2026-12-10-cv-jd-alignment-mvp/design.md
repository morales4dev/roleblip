# Design

## Context

See proposal.md for the motivation and the spec delta for the user-visible contract. The project is a script-first Python backend using an environment-configured LiteLLM provider. The tracked `roleblip` package currently contains only its package initializer; the CLI entry point is declared but not implemented, and the backend run instructions are placeholders.

## Goals / Non-Goals

**Goals:**
- Keep the first usable flow local-file-based and compatible with the existing Python CLI direction.
- Make the comparison predictable, inspectable, and limited to one provider request.
- Reuse useful public-skill analysis patterns without adding their unrelated workflows or loading their full instructions for each comparison.

**Non-Goals:**
- Add a browser integration, web scraper, document conversion pipeline, persistent job bank, or UI.
- Build an autonomous agent workflow for this capability.

## Decisions

1. **Use a local CLI with explicit file paths.** Add a `roleblip compare --cv <path.txt> --jd <path.md>` command. Validate that both files exist, are readable, non-empty UTF-8, and use the supported extensions before calling the model. This fits the existing script-first project and avoids introducing a web service or new dependencies. The alternative—accepting LinkedIn URLs—would make today's workflow depend on authentication, changing page structure, and site access. Users can copy the visible job-description text into a Markdown file themselves.

2. **Read files locally, then make one direct model request.** Python reads the two inputs and sends them together once through the configured LiteLLM provider. Do not dispatch a model tool, run an agent/tool loop, retry a malformed response, or preserve conversation state. Prompt the model for structured comparison data, validate it with the existing Pydantic dependency, then render the English Markdown report locally to standard output. Emit an explicit error if the provider fails or the response is invalid.

3. **Require evidence rather than a synthetic score.** Use a compact comparison instruction informed by the public [ResumeSkills job-description-analyzer](https://github.com/Paramchoudhary/ResumeSkills/blob/main/skills/job-description-analyzer/SKILL.md) and, for technical roles, [GitHub's technical-job-search skill](https://github.com/github/awesome-copilot/blob/main/skills/technical-job-search/SKILL.md): separate required from preferred criteria, show CV evidence, and distinguish partial matches from missing evidence. Ask for short verbatim CV excerpts and validate that each excerpt occurs in the normalized CV text before rendering. Do not use the ResumeSkills weighting or its unrelated tailoring, interview, and application-advice workflows. Keep the upstream files as references rather than copying or vendoring them.

4. **Do not persist comparison content.** The source files remain where the user put them; the CLI prints the result to standard output and does not create a history or report file. The report can be redirected by the user if they want to save it. The CV and JD contents are still sent to the configured provider for the comparison, so local file handling avoids provider use only up to that point.

## Risks / Trade-offs

- **The comparison sends sensitive CV/JD content to the configured provider and incurs model usage.** Make this explicit in operator documentation; do not log the raw contents.
- **The model may return unsupported evidence or malformed structured data.** Validate response shape and evidence excerpts locally; fail explicitly without retrying or emitting a partial success report.
- **Manual capture can include irrelevant page text.** Ask users to copy only the job description and allow normal Markdown headings and lists; automatic page extraction is deferred.
- **A qualitative status is less compact than a percentage.** It avoids implying false precision and preserves the evidence behind each assessment.

## Migration Plan

No persisted data or database schema needs migration. Implement the new CLI command and replace the backend README's placeholder run example with the supported CV and JD file workflow. Rollback consists of removing the new command and its tests; user-provided input files are not changed.
