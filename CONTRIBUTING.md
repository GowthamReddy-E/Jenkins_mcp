# Contributing

Thanks for helping improve Jenkins MCP!

1. Fork and create a branch from `jenkins-mcp-main` (the default branch): `git checkout -b feat/my-feature`
2. Install dev deps: `pip install -e ".[dev]"`
3. Make changes and add tests under `tests/`
4. Run `ruff check .` and `pytest`
5. Open a pull request into `jenkins-mcp-main` and fill in every section of the PR template
   (Fixes, Description, Root Cause, Test Case, Reviewers). The first line of the
   description is added to the PR title automatically, e.g. `Fixes: JIRA-123 --> feat: ...`

Please open an issue first for large changes.

## Automated review

Every PR gets an automatic GitHub Copilot review that follows
[.github/copilot-instructions.md](.github/copilot-instructions.md), plus path-specific rules in
[.github/instructions/](.github/instructions/). Claude Code uses [CLAUDE.md](CLAUDE.md). Keep these
files up to date when project conventions change.
