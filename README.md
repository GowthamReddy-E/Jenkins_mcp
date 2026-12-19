# Jenkins MCP Server

[![CI](https://github.com/GowthamReddy-E/Jenkins_mcp/actions/workflows/ci.yml/badge.svg?branch=jenkins-mcp-main)](https://github.com/GowthamReddy-E/Jenkins_mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)

An open-source [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server that lets AI assistants
(Claude Code, Claude Desktop, Cursor, …) work with **Jenkins**: **61 tools**, **3 prompts**, read-only mode,
and an audit log.

> **Status:** v0.3.0 ([changelog](CHANGELOG.md)). Read-only tools are tested against a live CloudBees CI 2.516
> controller; tools that change Jenkins are tested against a mocked Jenkins only. CI runs on Linux, macOS and Windows.

## What it can do

**Read access** (`JENKINS_READ_ONLY=true`, the safe default) lets the assistant look at everything and change
nothing. **Write access** (read-only off) adds tools that change Jenkins; MCP clients ask before running them.
✏️ = changes Jenkins, 🛑 = destructive or hard to undo.

| Area | With read access | With write access (adds) |
|---|---|---|
| **Insights**<br>(start here) | `analyze_build_failure`: why a build failed (result, agent, causes, parameters, commits, failed stage + error lines, failed tests, log tail)<br>`compare_builds`: what changed between a good and a bad build (parameters, agent, duration, commits, new test failures)<br>`list_failing_jobs`: failing / unstable / aborted jobs across folders<br>`wait_for_build`: wait for a queued or running build and return its result | |
| **Jobs** | `list_jobs`, `search_jobs` (across nested folders), `get_job` (health, last builds, parameters), `list_job_builds`, `get_job_config` (`config.xml`) | `trigger_build` ✏️ (with parameters; `wait=true` returns the result), `create_job` ✏️, `copy_job` ✏️, `enable_job` ✏️, `disable_job` 🛑, `rename_job` 🛑, `update_job_config` 🛑, `delete_job` 🛑 |
| **Builds** | `get_build` (status, causes, parameters), `get_build_log` (head/tail; big logs fetch only the end), `search_build_log` (regex + context), `get_test_report` (JUnit failures), `get_build_changes` (commits), `list_build_artifacts`, `get_build_artifact` (text files), `get_pipeline_stages` | `rebuild` ✏️ (same parameters), `stop_build` 🛑 |
| **Pipeline & multibranch** | `get_pending_inputs` (e.g. "Deploy to prod?"), `get_stage_log` (one stage), `get_scan_log` (branch indexing) | `submit_input` 🛑 (approve with parameters, or abort), `scan_multibranch` ✏️ |
| **Queue** | `get_queue` (what's waiting and why), `get_queue_item` (build number once started) | `cancel_queue_item` 🛑 |
| **Agents** | `list_nodes` (online, executors, labels), `get_node` (what it's building) | `take_node_offline` 🛑 (with reason), `bring_node_online` ✏️ |
| **Views** | `list_views`, `get_view` | `create_view` ✏️, `add_job_to_view` ✏️, `remove_job_from_view` ✏️, `delete_view` 🛑 (jobs are kept) |
| **Server** | `get_server_info` (version; connectivity check), `whoami` | `quiet_down` 🛑, `cancel_quiet_down` ✏️, `safe_restart` 🛑 (after running builds finish) |
| **Plugins** (admin) | `list_plugins` (filter, available updates), `get_plugin` (dependencies and dependents), `get_plugin_install_status` (restart needed?) | `install_plugin` 🛑 (install or update, with dependencies), `enable_plugin` ✏️, `disable_plugin` 🛑 (both apply after restart) |
| **Credentials** | `list_credentials`: IDs, types and descriptions, global or per folder. Never secret values | |
| **Access** (opt-in, CloudBees RBAC) | `list_groups`, `get_group` (roles, users, directory groups) | `add_group_member` 🛑, `remove_group_member` 🛑 (existing groups only; verified after each change) |

- Read-only mode loads 32 tools (34 with `access`). `access` loads only when named, e.g. `JENKINS_TOOLSETS=all,access`.
- Nested jobs use slash paths (`team/backend/api`); build numbers accept `lastBuild`, `lastFailedBuild`,
  `lastSuccessfulBuild`, `lastStableBuild`. List a multibranch job's branches and PRs with `list_jobs(folder="<job>")`.
- `access` only changes members of **existing** Jenkins RBAC groups (it never creates or deletes groups or changes roles).
  LDAP / Active Directory groups (`CN=…`) are managed in your company directory; they can only be *added as members*.
- Not included on purpose: the Groovy script console, which gives full control of the controller.

**Prompts** (slash commands, e.g. `/mcp__jenkins__investigate_failure`): `investigate_failure(job, build)` (root cause,
evidence, fix, confidence), `folder_health(folder)` (failing jobs with likely causes), `jenkins_health()` (version, queue,
offline agents, plugin updates, recommended actions).

**Example questions.** Read: *"What's failing in the team folder?"*, *"Why did build #315 of team/build/publish fail,
and what changed since the last good build?"*, *"Which tests failed in the last build of team/api?"*, *"Find jobs with
'deploy' in the name and show their last 5 results"*, *"Which agents are offline?"*, *"Which plugins have updates?"*.
Write: *"Re-run the last failed build of team/api and tell me if it passes"*, *"Approve the QA deploy with VERSION=2.4"*,
*"Take agent linux-07 offline: disk full"*, *"Add jdoe to team-builders"*.

**Efficiency.** Responses are trimmed before they reach the model (short types, no empty values, relative URLs),
job trees and plugin lists are cached for 60 s (cleared by any change), and multi-request tools fetch in parallel.
Measured on a real CloudBees controller: 15 typical calls 228 KB → **97 KB** and 25.6 s → **18.2 s**; "why did build X
fail?" in Claude Code 5 turns / 87k tokens / 18 s → **3 turns / 59k tokens / 12 s**.

## Setup

**Requirements** (macOS, Linux or Windows): Python **3.11+** (macOS ships 3.9; `brew install python@3.12`), network access to Jenkins
(connect the VPN for internal servers), and a Jenkins **username + API token**: your user → **Security** →
**API Token** → **Add new token** (older Jenkins: **Configure**). A public Jenkins with anonymous read needs no credentials.

| | **Option A: clone + `claude mcp add`** | **Option B: JSON config, no clone** |
|---|---|---|
| Install | `git clone` + virtualenv | nothing: `uvx` runs a tagged release from GitHub |
| Register | one `claude mcp add` command | a JSON block in the client's config file |
| Clients | Claude Code | Claude Desktop, Cursor, Claude Code (`.mcp.json`), any MCP client |

### Option A: clone + `claude mcp add`

<p align="center"><img src="docs/demo/setup-clone-cli.svg" alt="Animated walkthrough: clone, install, create a Jenkins API token, claude mcp add, ask Claude why a build failed" width="900"></p>

```bash
git clone https://github.com/GowthamReddy-E/Jenkins_mcp.git && cd Jenkins_mcp
python3.12 -m venv .venv && .venv/bin/pip install -e .
claude mcp add jenkins --scope user \
  -e JENKINS_URL=https://jenkins.example.com \
  -e JENKINS_USERNAME=your-username \
  -e JENKINS_API_TOKEN=your-api-token \
  -e JENKINS_READ_ONLY=true \
  -- "$(pwd)/.venv/bin/jenkins-mcp"
claude mcp list        # jenkins: ... ✔ Connected
```

`--scope user` makes it available in every project. Inside a session, `/mcp` lists the tools. To change a setting
(new token, toolsets), run `claude mcp remove jenkins --scope user`, then `add` again.

### Option B: JSON config, no clone (`uvx`)

<p align="center"><img src="docs/demo/setup-json-config.svg" alt="Animated walkthrough: install uv, create a Jenkins API token, paste the JSON config, restart and check" width="900"></p>

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) once (`brew install uv`; [Linux and Windows](#linux-and-windows)), add this to your
client's config file, and fully restart the client:

```json
{
  "mcpServers": {
    "jenkins": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/GowthamReddy-E/Jenkins_mcp.git@v0.3.0", "jenkins-mcp"],
      "env": {
        "JENKINS_URL": "https://jenkins.example.com",
        "JENKINS_USERNAME": "your-username",
        "JENKINS_API_TOKEN": "your-api-token",
        "JENKINS_READ_ONLY": "true"
      }
    }
  }
}
```

| Client | Config file |
|---|---|
| Claude Desktop | macOS `~/Library/Application Support/Claude/claude_desktop_config.json`, Windows `%APPDATA%\Claude\claude_desktop_config.json` |
| Cursor | `~/.cursor/mcp.json` (or `.cursor/mcp.json` in a project) |
| Claude Code | `.mcp.json` in a project, or `claude mcp add-json jenkins '<the "jenkins" object>' --scope user` |

- The first start downloads the server (~25 s); later starts use the cache. `@v0.3.0` pins a release; change the
  tag to upgrade ([releases](https://github.com/GowthamReddy-E/Jenkins_mcp/releases)).
- Already cloned? Use `"command": "/absolute/path/to/Jenkins_mcp/.venv/bin/jenkins-mcp"` without `args`.
- The file holds your token: keep it private. In a shared `.mcp.json`, Claude Code expands `"${JENKINS_API_TOKEN}"`.
- **Several Jenkins instances:** add one entry per instance with a unique name (e.g. `jenkins-prod` read-only and
  `jenkins-dev` with write access), and mention the instance in your question.
- **Debug:** `JENKINS_URL=… JENKINS_USERNAME=… JENKINS_API_TOKEN=… npx @modelcontextprotocol/inspector .venv/bin/jenkins-mcp`

### Linux and Windows

The steps are the same everywhere; only the commands and paths below differ. CI installs the server both ways on Ubuntu,
macOS and Windows and starts it like an MCP client, so these instructions are tested.

<p align="center"><img src="docs/demo/setup-linux.svg" alt="Animated walkthrough on Linux: install Python, git and uv; Option A with claude mcp add; Option B JSON config; check and ask" width="900"></p>
<p align="center"><img src="docs/demo/setup-windows.svg" alt="Animated walkthrough on Windows PowerShell: winget install; Option A with claude mcp add; Option B JSON config; restart, check and ask" width="900"></p>

| | Linux | Windows (PowerShell) |
|---|---|---|
| Install Python, git, uv | `sudo apt install -y python3.12 python3.12-venv git` (Fedora/RHEL: `sudo dnf install -y python3.12 git`), then `curl -LsSf https://astral.sh/uv/install.sh \| sh` | `winget install -e --id Python.Python.3.12`, `Git.Git`, `astral-sh.uv`; then open a new PowerShell window |
| Virtualenv (Option A) | `python3.12 -m venv .venv && .venv/bin/pip install -e .` | `py -3.12 -m venv .venv; .venv\Scripts\pip install -e .` |
| Server command | `"$(pwd)/.venv/bin/jenkins-mcp"`; continue lines with `\` | `"$PWD\.venv\Scripts\jenkins-mcp.exe"`; continue lines with a backtick `` ` `` |
| Config file (Option B) | Cursor `~/.cursor/mcp.json`; Claude Code `.mcp.json` | Claude Desktop `%APPDATA%\Claude\claude_desktop_config.json`; Cursor `%USERPROFILE%\.cursor\mcp.json` |
| Company CA | `sudo cp ca.crt /usr/local/share/ca-certificates/ && sudo update-ca-certificates` | Windows certificate store (usually installed by IT) |
| Audit log | `~/.jenkins-mcp/audit.jsonl` | `%USERPROFILE%\.jenkins-mcp\audit.jsonl` |
| If it doesn't start | Older distro without Python 3.11+: `uv python install 3.12` | App can't find `uvx`: run `where.exe uvx` and use that full path as `"command"` (write `\\` in JSON) |

### Turning on write access (without read-only)

<p align="center"><img src="docs/demo/setup-write-access.svg" alt="Animated walkthrough: precautions, register without read-only, Claude asks before a change, check the audit log" width="900"></p>

Remove `JENKINS_READ_ONLY=true`. Option A: run the same `claude mcp add` without that line. Option B: delete the line
or set it to `"false"`. Then load only the tools you need with `JENKINS_TOOLSETS`:

| `JENKINS_TOOLSETS` (read-only off) | Tools | Can change Jenkins |
|---|---|---|
| `insights,access`: only RBAC group members | 8 | **2** |
| `insights,builds,pipeline,queue`: run, stop, approve builds; no job edits | 22 | 5 |
| `triage` (includes `jobs`: also `delete_job`, `update_job_config`, …) | 35 | 13 |
| *(not set)*: everything except `access` | 57 | 25 |
| `all,access` | 61 | 27 |
| anything, with `JENKINS_READ_ONLY=true` | | **0** |

**Precautions**

1. **Least privilege.** The assistant can do exactly what its Jenkins user can do; use an account with only the needed permissions.
2. **Narrow toolsets.** Prefer the small combinations above over `triage` or "everything".
3. **Keep production read-only** where you can; try write mode on a test Jenkins or your own folder first.
4. **Read every request before approving it**, and never "always allow" 🛑 tools (`delete_job`, `submit_input`, `install_plugin`, `safe_restart`, `add_group_member`, …).
5. **Check the audit log:** `tail -f ~/.jenkins-mcp/audit.jsonl`.
6. **Know the undo:** `remove_group_member`, `enable_job` and `cancel_quiet_down` reverse their counterparts; **`delete_job` and `update_job_config` can't be undone** (save `get_job_config` first).
7. **Never paste tokens into a chat** or commit them; use one token per tool so each can be revoked alone.

To go back to safe mode, add `JENKINS_READ_ONLY=true` again.

## Configuration

Environment variables, set in the MCP client config or a `.env` file in the server's working directory (see `.env.example`).

| Variable | Default | Description |
|---|---|---|
| `JENKINS_URL` | **required** | Base URL, including any path prefix (`https://host/jenkins/team`) |
| `JENKINS_USERNAME`, `JENKINS_API_TOKEN` | – | Set both, or neither for anonymous access. Use an API token, not a password |
| `JENKINS_READ_ONLY` | `false` | Hide every tool that changes Jenkins (**recommended for production**) |
| `JENKINS_TOOLSETS` | all except `access` | Groups: `insights`, `jobs`, `builds`, `pipeline`, `queue`, `nodes`, `views`, `system`, `plugins`, `credentials`, `access` (opt-in). Presets: `triage` (insights, jobs, builds, pipeline, queue), `ops` (insights, jobs, queue, nodes, system, plugins), `all`. Mix them, e.g. `triage,nodes` |
| `JENKINS_AUDIT_LOG` | `~/.jenkins-mcp/audit.jsonl` | Audit log of every change; `off` keeps it only in the server log |
| `JENKINS_CA_BUNDLE` | – | Extra CA certificate (PEM), e.g. your company root CA |
| `JENKINS_VERIFY_SSL` | `true` | `false` disables TLS verification (last resort) |
| `JENKINS_TIMEOUT` | `30` | HTTP timeout in seconds |

**Supported Jenkins setups:** public Jenkins (only `JENKINS_URL`); self-hosted or cloud Jenkins (URL + username +
token); **CloudBees CI** (use the controller URL, not Operations Center; fields some controllers block are skipped and
listed in `unavailable_fields`); **internal Jenkins behind a VPN** (company CAs in the OS trust store are used
automatically, otherwise `JENKINS_CA_BUNDLE`); **corporate proxy** (`HTTPS_PROXY`). The server runs locally, so it reaches
whatever your machine reaches; cloud-hosted MCP connectors can't reach VPN-only servers.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `claude mcp list` shows **Failed** | Run `.venv/bin/jenkins-mcp` with the same variables in a terminal; usually `JENKINS_URL` is missing or only one of username/token is set |
| "Cannot reach Jenkins … VPN" | Connect the VPN; check that the URL opens in your browser |
| "TLS certificate … is not trusted" | Install the company CA in the OS trust store or set `JENKINS_CA_BUNDLE` (`JENKINS_VERIFY_SSL=false` only as a last resort) |
| `401` / `403` / `404` | Wrong or revoked token / missing permission (plugins, credentials and RBAC changes need admin or group-management rights) / job not found (nested jobs use `folder/job`) |
| A tool is missing | Hidden by `JENKINS_READ_ONLY` or `JENKINS_TOOLSETS` (`access` must be named explicitly); check `/mcp` |
| `get_job` shows `unavailable_fields` | The controller blocks those fields (common on CloudBees CI); everything else works |

## Security

- The token gives the assistant **your Jenkins user's permissions**; prefer a least-privilege account and read-only mode in production.
- Tools are annotated read / ✏️ / 🛑, and the server asks the model to confirm destructive actions with you.
- **Audit log:** every ✏️/🛑 call goes to `~/.jenkins-mcp/audit.jsonl` (mode 0600) and the server log: time, tool, Jenkins URL,
  user, arguments (password/token/secret-like values masked; long values such as `config_xml` stored as length + hash),
  outcome and duration.
- `list_credentials` never returns secrets (Jenkins doesn't expose them), and there's no script console.
- Keep secrets in the client config or a git-ignored `.env`; `.env.example` holds placeholders only. If a token is ever
  committed, **revoke it in Jenkins**: rewriting git history doesn't remove it from GitHub.
- Report vulnerabilities privately: see [SECURITY.md](SECURITY.md).

## Development

```bash
python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]" -c requirements-lock.txt   # same versions as CI
.venv/bin/pytest && .venv/bin/ruff check .   # a real MCP client talks to the server; Jenkins is mocked (respx)
```

**Layout:** `src/jenkins_mcp/` holds `server.py` (`create_server`), `config.py` (settings), `client.py` (async REST client,
TLS, cache, errors), `prompts.py`, `audit.py`, and `tools/` (one module per toolset; `_common.py` provides the `Registrar`,
compact output, parallel fetch and waiting). Also: `tests/`, `docs/demo/` (the setup videos and their generator),
`.github/` (CI on Linux 3.11–3.13, macOS and Windows, plus install smoke tests on all three; Dependabot; PR template;
PR-title workflow; CODEOWNERS),
`requirements-lock.txt` (tested versions), `CHANGELOG.md`, `SECURITY.md`.

**Adding a tool:** in `src/jenkins_mcp/tools/<name>.py`, write `register(t: Registrar)` and decorate each tool with `@t.read`,
`@t.write` or `@t.destructive`. Add the module to `TOOLSETS` in `tools/__init__.py`, raise `JenkinsError` for expected
failures (so the message reaches the model), and add a test.

**Contributing:** branch from `jenkins-mcp-main` and open a PR into it, filling in every section of the
[PR template](.github/pull_request_template.md) (Fixes, Description, Root Cause, Test Case, Reviewers). The first line
(`Fixes: JIRA-123`) is added to the PR title automatically. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
