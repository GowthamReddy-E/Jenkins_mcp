---
applyTo: "src/jenkins_mcp/tools/**"
---
# Tool module rules

- Each module exposes `register(t: Registrar)`. New modules must be added to `TOOLSETS` in
  `tools/__init__.py` (the key is the `JENKINS_TOOLSETS` group name).
- Choose the decorator by effect, not by HTTP method:
  - `@t.read`: no side effects (GET only).
  - `@t.write`: reversible changes (trigger build, enable job, add job to view, bring node online).
  - `@t.destructive`: irreversible or high-impact (delete, stop, approve input, restart, disable,
    install or disable plugin, overwrite config, take node offline, quiet down).
  Read-only mode (`JENKINS_READ_ONLY=true`) hides `write` and `destructive` tools; a wrong decorator
  breaks that safety guarantee.
- Get the client with `jenkins_from(ctx)`; build job URLs with `job_path("folder/job")`, never by
  string-joining user input.
- Validate free-form identifiers that end up in paths or XML (see `_check_name`, `_check_new_name`,
  `_ID_RX`), and raise `JenkinsError` with a helpful message on bad input.
- Return JSON-serializable dicts/lists with only useful fields; bound text with `truncate()`.
- Handle "feature not available" 404s gracefully when a plugin may be missing (see
  `get_test_report`, `get_pipeline_stages`) instead of failing.
- Docstrings are user-facing for the model: say what it returns, required permissions, and for
  write/destructive tools what changes and whether it's reversible.
