# Changelog

All notable changes to this project. The format follows [Keep a Changelog](https://keepachangelog.com/),
and versions follow [Semantic Versioning](https://semver.org/).

## [0.3.0] - 2026-12-20

### Added
- **`access` toolset (opt-in)** for CloudBees RBAC groups: `list_groups`, `get_group`,
  `add_group_member` 🛑, `remove_group_member` 🛑, at the root or on folders. Only membership of
  existing groups changes; each change is verified by re-reading the group and is audited. Not loaded
  by default or by the `all` preset; enable with `JENKINS_TOOLSETS=all,access`.

## [0.2.1] - 2026-12-19

### Fixed
- `compare_builds` compared a build with itself when the latest build was UNSTABLE (Jenkins counts
  UNSTABLE as "successful"). The default "good" build is now `lastStableBuild`, and comparing a build
  with itself returns a clear message.
- `get_build_log` (tail) downloads only the end of big logs: 10.9 s → 1.2 s on a 35 MB log. Hidden
  console annotations are removed and CRLF is normalized. Falls back to the full log when needed.
- `analyze_build_failure` scans only the last ~200k characters of big freestyle logs, and no longer
  lists Jenkins' closing `Finished: FAILURE` line as an error line.

### Changed
- Dependabot updates `requirements-lock.txt` (renamed from `requirements.lock`); the PR-title
  workflow only uses filled-in `Fixes:` lines and skips bot PRs. (#21)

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

[0.3.0]: https://github.com/GowthamReddy-E/Jenkins_mcp/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/GowthamReddy-E/Jenkins_mcp/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/GowthamReddy-E/Jenkins_mcp/compare/a07eb95...v0.2.0
[0.1.0]: https://github.com/GowthamReddy-E/Jenkins_mcp/commit/a07eb95
