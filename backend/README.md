# RoleBlip backend

Operator runbook for the Python agent core.

## Stack

Python 3.12-3.13. Dependencies and supported Python versions are declared in `pyproject.toml`, with exact resolutions in `uv.lock`. The local environment is `.venv`.

The importable async agent core and CLI live under `src/roleblip/`. Self-contained comparisons use one direct LiteLLM request. Requests that need model-directed tool actions use registered OpenAI Agents SDK `@function_tool`s in a bounded explicit Python loop, without the SDK Runner.

## Setup

The backend environment lives at `.venv` and is managed by uv. From this directory (`backend/`):

```bash
uv sync --locked
```

Copy `.env.example` to `.env` at the **repo root** (one directory above this file). Set `MODEL_NAME` to a LiteLLM provider/model identifier and set that provider's API key, such as `OPENAI_API_KEY`. `.env` is gitignored.

## Run

From this directory:

```bash
uv run --locked roleblip compare --cv /path/to/cv.txt --jd /path/to/job-description.md
```

Export your CV from Word as plain text (`.txt`). On the job page, select and copy only the job description, paste it into a text editor, and save it as Markdown (`.md`). Saving the whole browser page usually creates HTML, not Markdown.

The report is printed to standard output. Use `--help` for command options.

Each valid comparison makes one direct request to the configured LiteLLM provider.
The CV and job-description text are sent to that provider and use input/output tokens
according to its pricing. Review the provider's privacy and retention terms before
sending sensitive documents. RoleBlip does not log or persist the raw input contents;
the comparison report is printed to standard output.

## Test

From this directory:

```bash
uv run --locked python -m pytest
```

Offline unit tests live in `tests/unit/` and mock model responses; they do not require provider credentials or network access. They cover configured provider routing, the one-shot English contract, clarification, unsupported and failure outcomes, internal tool iteration, and isolation across consecutive invocations. A live provider smoke test is optional and requires provider credentials.
