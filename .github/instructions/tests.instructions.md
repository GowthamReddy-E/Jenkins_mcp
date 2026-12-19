---
applyTo: "tests/**"
---
# Test rules

- Never call a real Jenkins: mock HTTP with `respx` (`@respx.mock`) against `https://ci.test`.
- Test tools end to end through the MCP client: `call(...)`, `tool_names(...)` and `server(...)` in
  `tests/test_tools.py` use `mcp.Client` against `create_server(Settings(...))`.
- Build settings with `Settings(_env_file=None, ...)` so a developer's local `.env` can't leak in.
- For write tools, assert the exact request (path, query params, body, content type), not just
  that it succeeded. For errors, assert `is_error` and that the helpful message reaches the client.
- No real credentials, hostnames or job names from real systems in fixtures.
