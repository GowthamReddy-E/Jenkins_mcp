# Review instructions: Jenkins MCP server

Python 3.11+ MCP server (official MCP SDK v2, `MCPServer`) that exposes the Jenkins REST API as
tools. Code: `src/jenkins_mcp/`. Tests: `tests/`. Default branch: `jenkins-mcp-main`.

## Block the PR (comment as must-fix) if you see
- **Secrets**: real URLs, usernames, tokens or passwords in any file, especially `.env.example`,
  which must contain placeholders only (`https://jenkins.example.com`, `your-username`,
  `your-api-token`). A `.env` file must never be committed.
- A tool that changes Jenkins registered with `@t.read`. Anything that POSTs or changes state must be
  `@t.write`; irreversible or high-impact actions (delete, stop, approve input, restart, disable,
  install/disable plugin, overwrite config, take node offline) must be `@t.destructive`.
- Expected failures raised as plain `Exception`/`ValueError` inside tools. Use
  `jenkins_mcp.client.JenkinsError`; other exceptions are hidden from the model as a generic error.
- Logging, returning or echoing credentials or the `Authorization` header.
- A Groovy script console / `scriptText` tool, or anything that runs arbitrary code on the controller.
- Access tools that create/delete RBAC groups or change roles, or `access` leaving `OPT_IN`.
- User input put into XML, URLs or paths without validation or escaping (job paths go through
  `job_path()`, plugin ids through `_check_name()`, XML attributes through `quoteattr`).
- `verify=False` or TLS checks disabled by default (only via `JENKINS_VERIFY_SSL=false`).

## Also check
- New tools have a clear docstring: the model reads it to choose the tool. Mention required
  permissions, aliases (`lastBuild`, ...) and side effects.
- Large outputs are bounded (`truncate()`, `limit`/`max_*` parameters). Never return a full console
  log or unbounded lists.
- Jenkins requests use `tree=` to fetch only needed fields. Some controllers (CloudBees CI) reject
  `color`, `healthReport`, `inQueue`, `lastBuild` on single-job requests; see `get_job` for the fallback.
- Every new tool has a test in `tests/test_tools.py`, and behavior changes update `README.md`
  (tool tables, ✏️/🛑 markers, env vars) and `.env.example` when settings change.
- Python 3.11 compatible (CI runs 3.11–3.13): no 3.12+ only syntax; no `"` reused inside f-strings.
- Async all the way: no blocking `requests`/`time.sleep` in tools; use the shared `JenkinsClient`.
  Independent requests must run via `gather_limited` (not sequential awaits in a loop).
- Don't hand-strip `_class`/nulls/URLs: `compact()` does it for every tool. Don't cache anything
  that a write tool can change without going through `client.post` (which clears the cache).
- `ruff` rules pass (line length 100).

- `.github/workflows/ci.yml`: the `test` job's name/matrix is bound to required status checks;
  renaming it blocks every PR. Dependency changes: update `pyproject.toml` ranges and `requirements-lock.txt`.

## PR conventions
- The description follows the template: Fixes / Description / Root Cause / Test Case / Reviewers.
  Flag empty or placeholder sections.
- Commits: conventional style (`feat:`, `fix:`, `docs:`, `chore:`, `ci:`).
- Changes under `.github/workflows/` must not use `pull_request_target` (blocked on public repos)
  or check out and run PR code with write permissions.

Keep comments specific and actionable; skip pure style nits that ruff would catch.
