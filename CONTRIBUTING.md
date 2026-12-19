# Contributing

Thanks for helping improve Jenkins MCP!

1. Fork and create a branch from `jn_2026_12` (the default branch): `git checkout -b feat/my-feature`
2. Install dev deps: `pip install -e ".[dev]"`
3. Make changes and add tests under `tests/`
4. Run `ruff check .` and `pytest`
5. Open a pull request into `jn_2026_12` and fill in every section of the PR template
   (Fixes, Description, Root Cause, Test Case, Reviewers). The first line of the
   description is added to the PR title automatically, e.g. `Fixes: JIRA-123 --> feat: ...`

Please open an issue first for large changes.
