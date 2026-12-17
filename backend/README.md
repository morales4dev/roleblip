# RoleBlip backend

Setup and operation index for the Python agent core.

## Stack

Python 3.12-3.13. Dependencies and supported Python versions are declared in `pyproject.toml`, with exact resolutions in `uv.lock`. The local environment is `.venv`.

The importable core and CLI live under `src/roleblip/`. Capability packages are separated into `comparison/`, `gmail/`, and `linkedin/`; `cli.py` dispatches commands across them. Self-contained comparisons use one direct LiteLLM request. Requests that need model-directed tool actions use registered OpenAI Agents SDK `@function_tool`s in a bounded explicit Python loop, without the SDK Runner.

## Setup

The backend environment lives at `.venv` and is managed by uv. From this directory (`backend/`):

```bash
uv sync --locked
```

For the comparator, copy `.env.example` to `.env` at the **repo root** (one directory above this file). Set `MODEL_NAME` to a LiteLLM provider/model identifier and set that provider's API key, such as `OPENAI_API_KEY`. `.env` is gitignored. The importer uses separate Gmail OAuth credentials; the parser needs neither Gmail nor model credentials.

## Operations

Each operation is independently callable from the CLI or a Python script. There is
no global orchestration engine. Follow its runbook for inputs, outputs, examples,
failure handling, and safe operation:

- [LinkedIn alert importer](runbooks/importer.md): Gmail authorization, checklist
  collection, deduplication, and diagnostics.
- [LinkedIn job batch parser](runbooks/parser.md): typed extraction, semantic
  validation, pacing, durable HTML caching, cumulative JSON, and recovery.
- [CV-to-job comparator](runbooks/comparator.md): text inputs, provider setup,
  evidence-based reporting, privacy, and cost.

Do not run competing importer/parser writers or edit their persistent files during
a run. Existing workflows do not coordinate concurrent changes.

## Test

From this directory:

```bash
uv run --locked python -m pytest
```

Offline unit tests live in `tests/unit/` and mock model responses; they do not require provider credentials or network access. They cover configured provider routing, the one-shot English contract, clarification, unsupported and failure outcomes, internal tool iteration, and isolation across consecutive invocations. A live provider smoke test is optional and requires provider credentials.
