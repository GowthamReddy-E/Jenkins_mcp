# Changelog

All notable changes to this project. The format follows [Keep a Changelog](https://keepachangelog.com/),
and versions follow [Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-12-19

### Added
- **57 tools** in 10 groups: jobs, builds, pipeline & multibranch, queue, nodes, views, system,
  plugins, credentials, and **insights** (`analyze_build_failure`, `compare_builds`,
  `list_failing_jobs`, `wait_for_build`; `trigger_build(wait=true)`). (#5, #6, #9)
- **3 MCP prompts** (slash commands): `investigate_failure`, `folder_health`, `jenkins_health`. (#9)
- **Read-only mode** (`JENKINS_READ_ONLY`) and read / write / destructive tool annotations. (#5)
- `JENKINS_TOOLSETS` with presets `triage`, `ops`, `all`. (#6, #9)
- Public Jenkins (anonymous) and internal Jenkins (OS trust store, `JENKINS_CA_BUNDLE`). (#2)
- **Audit log** of every tool call that changes Jenkins (`JENKINS_AUDIT_LOG`). Secrets are redacted.
- Compact tool output, 60s cache for job trees and plugin lists, parallel requests. Measured
  −57% response size and −32% tokens per "why did it fail?" question. (#9)
- Animated setup walkthrough in the README. (#10)
- CI on Linux (Python 3.11–3.13) plus macOS and Windows; Dependabot; `requirements-lock.txt`;
  `SECURITY.md`; Copilot review instructions; PR template; PR-title workflow. (#3, #8)

### Changed
- **Python 3.11+ is required** (was 3.10+): MCP SDK 2.4 requires 3.11, and Python 3.10 reached
  end-of-life in October 2026. CI now tests 3.11–3.13 on Linux, plus macOS and Windows.

### Fixed
- `get_job` on CloudBees CI controllers that block some job fields (falls back, lists
  `unavailable_fields`). (#6)
- Error messages (VPN, TLS, 401/403/404 hints) now reach the model instead of a generic
  "Error executing tool". (#5)

## [0.1.0] - 2026-12-19

### Added
- Initial project structure and 7 basic tools (jobs, builds, queue). (#1)

[0.2.0]: https://github.com/GowthamReddy-E/Jenkins_mcp/compare/a07eb95...v0.2.0
[0.1.0]: https://github.com/GowthamReddy-E/Jenkins_mcp/commit/a07eb95
