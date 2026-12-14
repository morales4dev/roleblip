# Python

## Layer 1 — generic small Python

- Type hints on new and changed public functions.
- Every public function, method, and class must have a docstring. One concise sentence is enough to describe an operation and, where relevant, its result, side effects, or errors. A simple data class may briefly describe the value it represents; an exception class should say when it is raised. Private names beginning with `_` do not need docstrings unless their behavior is non-obvious.
- Use Pydantic at non-LLM Python boundaries such as configuration objects and parsed JSON. Declare Pydantic dependencies directly in `backend/pyproject.toml` when application code requires them.
- Do not invent APIs, SDK methods, or library behavior. If it is not in the pin or Context7, do not guess.
- SOLID, DRY, PEP 8.
- Named errors; do not swallow with bare `except`.
- Validate input at boundaries.
- Structured logs (event + fields), not ad-hoc print for new operational logging.
- Early return; keep the happy path unindented.
- Secrets stay in env (`.env` gitignored). Names only in `.env.example`. Never commit secrets.

## Layer 2 — RoleBlip stack

- Layout: importable core under `backend/src/roleblip/`, tests under `backend/tests/unit/`, environment at `backend/.venv`.
- Declare direct dependencies and supported Python versions in `backend/pyproject.toml`; keep `backend/uv.lock` committed and use `uv sync --locked`.
- Supported Python range is `>=3.12,<3.14`.
- Use LiteLLM's async Python SDK directly for model calls, with a provider/model identifier in runtime configuration and provider credentials in environment variables. The CLI starts the event loop once; no separate proxy client lifecycle is required.
- Use `pydantic-settings` and `python-dotenv` for environment-backed settings; use PyYAML's safe loader before Pydantic validation.
- Keep orchestration explicit in Python, without the Agents SDK Runner. For self-contained requests whose inputs are already available and that require no model-directed tool action, use one direct LiteLLM request. When a request requires model-directed tool actions, define typed tools with the Agents SDK's `@function_tool`, dispatch only registered tools, and use a bounded explicit Python loop. Validate each batch before dispatch and propagate tool failures from `run_agent`. The MVP caller uses `assess`: one CV + one job description in yields one evidence-based comparison out, with all model/tool activity within that invocation and no retained history. It may use the direct request path when no tool action is needed, and the tool loop when tools are required; both paths must expose processing failures.
- Runner-managed approvals, guardrails, dynamic enablement, timeouts, and deferred loading are not supported by the current tool adapter.
- Store secrets in environment variables (`.env` is gitignored); `.env.example` contains names and non-secret placeholders only.
