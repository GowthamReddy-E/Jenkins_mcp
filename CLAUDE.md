# Jenkins MCP server

Python 3.11+ MCP server (MCP SDK v2 `MCPServer`, httpx, pydantic-settings) exposing the Jenkins REST
API as 61 tools (4 opt-in) plus 3 prompts. Default branch: `jenkins-mcp-main`.

## Commands
- Setup: `python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]" -c requirements-lock.txt`
- Test: `.venv/bin/pytest -q`. Lint: `.venv/bin/ruff check .`
- Run (stdio): `.venv/bin/jenkins-mcp` (reads `JENKINS_*` env vars or `.env`)

## Layout
- `src/jenkins_mcp/server.py`: `create_server(settings)`; `config.py`: settings;
  `client.py`: `JenkinsClient`, `JenkinsError`, `job_path()`
- `src/jenkins_mcp/tools/<group>.py`: `register(t: Registrar)`, tools decorated with
  `@t.read` / `@t.write` / `@t.destructive`; groups and presets in `tools/__init__.py`
- `tools/insights.py`: one-call analysis tools; `prompts.py`: MCP prompts
- `tools/_common.py`: `compact()` is applied to every tool's dict/list output automatically;
  `gather_limited()` for parallel requests; `wait_for_build()` for polling
- `tests/test_tools.py`: end-to-end tests through `mcp.Client`, Jenkins mocked with `respx`

## Rules
- Pick the decorator by effect: anything that changes Jenkins is write or destructive (read-only
  mode relies on it). Raise `JenkinsError` for expected failures so the model sees the message.
- Bound outputs (`truncate`, limits), use `tree=` to fetch only needed fields, validate identifiers
  that go into URLs or XML. Fan out with `gather_limited`, never one request per item in a loop.
  Cache only reads (`get_json(..., cache_ttl=...)`); any POST clears the cache.
- Every new tool: a test, plus its name in the README "What it can do" table (read column, or the
  write column with ✏️/🛑).
- **Secrets:** `.env.example` holds placeholders only; never commit `.env`. Review
  `git diff --staged` before committing; never use a blind `git add -A` when `.env*` files changed.
- No Groovy script console tool. `access` (RBAC membership) stays opt-in (`OPT_IN`) and only edits
  members of existing groups.
- Write/destructive tools are audited automatically (`audit.py`). Tests must never write to the real
  `~/.jenkins-mcp` (`tests/conftest.py` redirects `JENKINS_AUDIT_LOG`).
- CI job `test` is bound to required checks `test (3.11|3.12|3.13)`: never rename it or add matrix
  keys; add new jobs instead. Bump the version in both `pyproject.toml` and `__init__.py`, and add a
  CHANGELOG entry.
- Commits: conventional (`feat:`, `fix:`, `docs:` ...); body sections Description / Root Cause /
  Test Case, then `Fixes: <user or Jira>`. PRs into `jenkins-mcp-main` use the PR template.
