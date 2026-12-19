# Jenkins MCP Server

[![CI](https://github.com/GowthamReddy-E/Jenkins_mcp/actions/workflows/ci.yml/badge.svg?branch=jenkins-mcp-main)](https://github.com/GowthamReddy-E/Jenkins_mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)

An open-source [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server that lets AI
assistants (Claude Code, Claude Desktop, Cursor and others) work with **Jenkins**: find jobs,
investigate failed builds (logs, tests, pipeline stages), approve pipeline inputs, check agents and
the queue, manage plugins and RBAC group members, and more. It offers **61 tools**, **3 ready-made prompts**, and a
**read-only mode** for production.

> **Status:** v0.3.0 ([changelog](CHANGELOG.md)). All read-only tools are tested against a live CloudBees CI
> 2.516 controller. Tools that change Jenkins are tested against a mocked Jenkins only (see
> [Turning on write access](#turning-on-write-access-without-read-only)). The test suite runs on Linux, macOS and Windows.

## Setup: two ways

Both run the server **locally** (your MCP client starts it). Pick one:

| | **Option A: clone + `claude mcp add`** | **Option B: JSON config, no clone** |
|---|---|---|
| Install | `git clone` + virtualenv | nothing: `uvx` fetches a tagged release from GitHub |
| Register | one `claude mcp add` command | paste a JSON block into the client's config file |
| Clients | Claude Code | Claude Desktop, Cursor, Claude Code (`.mcp.json`), any MCP client |
| Best for | contributors, hacking on the code | everyone else |

### Option A: clone + `claude mcp add`

<p align="center">
  <img src="docs/demo/setup-clone-cli.svg" alt="Animated walkthrough: clone, install, create a Jenkins API token, claude mcp add, ask Claude why a build failed" width="900">
</p>

```bash
# 1. Install (needs Python 3.11+; on macOS: brew install python@3.12)
git clone https://github.com/GowthamReddy-E/Jenkins_mcp.git
cd Jenkins_mcp
python3.12 -m venv .venv
.venv/bin/pip install -e .

# 2. Register with Claude Code (read-only to start)
claude mcp add jenkins --scope user \
  -e JENKINS_URL=https://jenkins.example.com \
  -e JENKINS_USERNAME=your-username \
  -e JENKINS_API_TOKEN=your-api-token \
  -e JENKINS_READ_ONLY=true \
  -- "$(pwd)/.venv/bin/jenkins-mcp"

# 3. Check it
claude mcp list        # jenkins: ... ✔ Connected
```

### Option B: JSON config, no clone (`uvx`)

<p align="center">
  <img src="docs/demo/setup-json-config.svg" alt="Animated walkthrough: install uv, create a Jenkins API token, paste the JSON config, restart and check" width="900">
</p>

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) once (`brew install uv` on macOS).
   It provides `uvx`, which downloads, caches and runs the server; Python 3.11+ is fetched
   automatically if needed.
2. Add this to your client's MCP config file, then fully restart the client:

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
|--------|-------------|
| Claude Desktop (macOS) | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| Claude Desktop (Windows) | `%APPDATA%\Claude\claude_desktop_config.json` |
| Cursor | `~/.cursor/mcp.json` (or `.cursor/mcp.json` in a project) |
| Claude Code | `.mcp.json` in a project, or `claude mcp add-json jenkins '<the "jenkins" object>' --scope user` |

- The first start downloads and builds the server (about 25 s); later starts use the cache.
- `@v0.3.0` pins a release. To upgrade, change the tag (see [Releases](https://github.com/GowthamReddy-E/Jenkins_mcp/releases)).
- Already cloned (Option A)? You can also use `"command": "/absolute/path/to/Jenkins_mcp/.venv/bin/jenkins-mcp"`
  with no `args`.
- The file now contains your API token: keep it private and never commit it. For a shared
  `.mcp.json`, Claude Code expands variables, so you can write `"JENKINS_API_TOKEN": "${JENKINS_API_TOKEN}"`.

Then start a new session and ask, for example: *"Why did the last build of team/api fail?"*

### Turning on write access (without read-only)

<p align="center">
  <img src="docs/demo/setup-write-access.svg" alt="Animated walkthrough: precautions, register without read-only, Claude asks before a change, check the audit log" width="900">
</p>

Both setups above use `JENKINS_READ_ONLY=true`, the safe default. Without it, the server also loads
tools that **change Jenkins** (✏️/🛑 in the [tool tables](#tools)): triggering and stopping builds,
approving pipeline inputs, deleting jobs, installing plugins, restarting, changing RBAC group members, ...

| `JENKINS_TOOLSETS` (with read-only off) | Tools | Can change Jenkins |
|---|---|---|
| `insights,access`: only manage RBAC group members | 8 | **2** (`add_group_member`, `remove_group_member`) |
| `insights,builds,pipeline,queue`: run, stop, approve builds; no job edits | 22 | 5 |
| `triage` (includes `jobs`, so also `delete_job`, `update_job_config`, ...) | 35 | 13 |
| *(not set)*, i.e. everything except `access` | 57 | 25 |
| `all,access` | 61 | 27 |
| any, **with `JENKINS_READ_ONLY=true`** | | **0** |

**Precautions before you turn it on**

1. **Use a least-privilege Jenkins account.** The assistant can do exactly what that user can do,
   no more. A dedicated account with only the needed folder permissions limits the blast radius.
2. **Load only what you need** with `JENKINS_TOOLSETS` (table above). Prefer the narrow combinations
   over `triage` or "everything".
3. **Keep production read-only** where you can. Try write mode on a test Jenkins, or a folder you
   own, first. A separate entry works well, e.g. `jenkins-prod` (read-only) next to `jenkins-test`
   (write); see [Multiple Jenkins instances](#multiple-jenkins-instances).
4. **Read every request before approving it.** MCP clients ask before running a tool. Don't
   choose "always allow" for 🛑 tools such as `delete_job`, `submit_input`, `install_plugin`,
   `safe_restart` or `add_group_member`.
5. **Check the audit log:** every change is recorded in `~/.jenkins-mcp/audit.jsonl`
   (`tail -f ~/.jenkins-mcp/audit.jsonl`), with secrets masked.
6. **Know the undo:** `remove_group_member` reverses `add_group_member`, `enable_job` reverses
   `disable_job`, `cancel_quiet_down` reverses `quiet_down`. **`delete_job` and
   `update_job_config` can't be undone** (save `get_job_config` first).
7. **Never paste tokens into a chat** or commit them. Use one token per tool, so you can revoke
   them one by one.

**How to turn it on**

- **Option A (Claude Code):** register again without `-e JENKINS_READ_ONLY=true`:
  ```bash
  claude mcp remove jenkins --scope user
  claude mcp add jenkins --scope user \
    -e JENKINS_URL=https://jenkins.example.com \
    -e JENKINS_USERNAME=your-username \
    -e JENKINS_API_TOKEN=your-api-token \
    -e JENKINS_TOOLSETS=insights,access \
    -- "$(pwd)/.venv/bin/jenkins-mcp"
  ```
- **Option B (JSON config):** in the `env` block, delete the `"JENKINS_READ_ONLY": "true"` line
  (or set it to `"false"`), add e.g. `"JENKINS_TOOLSETS": "insights,access"`, and restart the client.
- **To go back to safe mode:** add `JENKINS_READ_ONLY=true` again.

### Example questions

- "Show the Jenkins version and list the top-level jobs."
- "What's failing in the team folder?"
- "Find jobs with 'deploy' in the name and show their last 5 results."
- "Why did build #315 of team/build/publish fail? And what changed since the last good build?"
- "Which tests failed in the last build of team/api?"
- "Trigger team/api with ENV=qa and tell me if it passes." *(needs full access)*
- "Is any pipeline waiting for approval?" *(approving needs full access)*
- "Which agents are offline, and how busy are the executors?"
- "Who is in the team-builders group? Add jdoe to it." *(the second part needs `access` and write access)*
- "Which plugins have updates available?"

## Tools

61 tools in 11 groups (57 loaded by default; `access` is opt-in). ✏️ marks tools that change Jenkins; 🛑 marks destructive ones. MCP clients use
these annotations to ask for confirmation.

- `JENKINS_READ_ONLY=true` hides every ✏️/🛑 tool (32 read-only tools remain, 34 with `access`).
  To turn write tools on, see [Turning on write access](#turning-on-write-access-without-read-only).
- `JENKINS_TOOLSETS` loads only what you need, which keeps the tool list small for the model:
  presets `triage` (insights, jobs, builds, pipeline, queue), `ops` (insights, jobs, queue, nodes,
  system, plugins), `all`; or groups `insights`, `jobs`, `builds`, `pipeline`, `queue`, `nodes`,
  `views`, `system`, `plugins`, `credentials`, and the opt-in `access`. Mix them: `triage,nodes`.

**Insights** (one call instead of many; start here)
| Tool | Description |
|------|-------------|
| `analyze_build_failure` | "Why did it fail?": result, agent, causes, parameters, commits, failed stage with its error lines, failed tests, log tail |
| `compare_builds` | "What changed?": last good vs. bad build, with parameter, agent and duration changes, commits in between, newly failing tests |
| `list_failing_jobs` | "What's broken?": failing / unstable / aborted jobs across nested folders |
| `wait_for_build` | Wait for a queued or running build to finish and return its result (with progress updates) |

Not included on purpose: the Groovy script console. It gives full control of the Jenkins controller.

**Jobs**
| Tool | Description |
|------|-------------|
| `list_jobs` | List jobs at root or inside a folder |
| `search_jobs` | Find jobs by name across nested folders |
| `get_job` | Job details, health, last builds, parameters |
| `list_job_builds` | Recent builds with result and duration |
| `get_job_config` | The job's `config.xml` |
| `trigger_build` ✏️ | Trigger a build (with optional parameters); returns the queue id. `wait=true` also waits for the result |
| `enable_job` ✏️ | Enable a disabled job |
| `disable_job` 🛑 | Disable a job |
| `create_job` ✏️ | Create a job from `config.xml` (optionally in a folder) |
| `copy_job` ✏️ | Copy an existing job |
| `update_job_config` 🛑 | Replace a job's `config.xml` |
| `rename_job` 🛑 | Rename a job |
| `delete_job` 🛑 | Permanently delete a job and its builds |

**Builds**
| Tool | Description |
|------|-------------|
| `get_build` | Status, result, duration, causes, parameters |
| `get_build_log` | Console output (truncated, head or tail) |
| `search_build_log` | Regex search in the console log, with context lines |
| `get_test_report` | JUnit summary and failed test details |
| `get_build_changes` | SCM commits included in the build |
| `list_build_artifacts` | Archived artifacts |
| `get_build_artifact` | Read a text artifact |
| `get_pipeline_stages` | Pipeline stages with status and duration (Pipeline Stage View plugin) |
| `stop_build` 🛑 | Abort a running build |
| `rebuild` ✏️ | Re-run a build with the same parameters |

**Pipeline & multibranch**
| Tool | Description |
|------|-------------|
| `get_pending_inputs` | `input` steps a build is waiting on (e.g. "Deploy to prod?") |
| `submit_input` 🛑 | Approve (with parameters) or abort a pending `input` |
| `get_stage_log` | Log of a single Pipeline stage |
| `scan_multibranch` ✏️ | "Scan Multibranch Pipeline Now" / organization folder scan |
| `get_scan_log` | Latest branch-indexing log |

Branches and PRs of a multibranch job are listed with `list_jobs(folder="<multibranch job>")`.

**Queue, nodes, views, system**
| Tool | Description |
|------|-------------|
| `get_queue` | Items waiting in the build queue, and why |
| `get_queue_item` | Queue item status; gives the build number once started |
| `cancel_queue_item` 🛑 | Remove an item from the queue |
| `list_nodes` | Agents with online status, executors and labels |
| `get_node` | One agent's details and what it is building |
| `take_node_offline` 🛑 | Mark an agent temporarily offline (with a reason) |
| `bring_node_online` ✏️ | Bring an agent back online |
| `list_views` | Views at the root |
| `get_view` | Jobs in a view |
| `create_view` ✏️ | Create a list view |
| `add_job_to_view` ✏️ / `remove_job_from_view` ✏️ | Manage the jobs in a view |
| `delete_view` 🛑 | Delete a view (jobs are kept) |
| `get_server_info` | Jenkins version and mode; quick connectivity check |
| `whoami` | The user the server is connected as |
| `quiet_down` 🛑 / `cancel_quiet_down` ✏️ | Stop / resume starting new builds (maintenance) |
| `safe_restart` 🛑 | Restart once running builds finish (e.g. after plugin installs) |
| `list_credentials` | Credential IDs, types and descriptions, never secret values (global or per folder) |

**Plugins** (most need admin permission)
| Tool | Description |
|------|-------------|
| `list_plugins` | Installed plugins; filter by name or to those with updates |
| `get_plugin` | Version, state, dependencies, and which plugins depend on it |
| `get_plugin_install_status` | Progress of installs/updates; whether a restart is required |
| `install_plugin` 🛑 | Install or update a plugin (and its dependencies) |
| `enable_plugin` ✏️ | Enable a disabled plugin (applies after restart) |
| `disable_plugin` 🛑 | Disable a plugin (applies after restart) |

Nested jobs use slash paths, e.g. `team/backend/api`. Build numbers accept aliases like `lastBuild`, `lastFailedBuild` and `lastSuccessfulBuild`.

**Access** (opt-in: load with `JENKINS_TOOLSETS=all,access`; needs CloudBees RBAC and group-management permission)
| Tool | Description |
|------|-------------|
| `list_groups` | RBAC groups at the root or on a folder, with roles and members |
| `get_group` | One group: roles, role assignments, users and directory groups |
| `add_group_member` 🛑 | Add a Jenkins user ID or a directory group to an existing RBAC group (grants its roles) |
| `remove_group_member` 🛑 | Remove a user or directory group from an RBAC group |

Only membership of **existing** Jenkins RBAC groups changes; groups and roles are never created,
deleted or re-assigned, and each change is verified by re-reading the group. Directory groups
(LDAP / Active Directory, e.g. `CN=team,OU=Groups,...`) are managed in your company directory, not
in Jenkins: this server can add them *as members* of a Jenkins group, but can't change them.

### Prompts (slash commands)

Ready-made workflows. In Claude Code, type `/` and pick them, e.g. `/mcp__jenkins__investigate_failure`.

| Prompt | Arguments | What it does |
|--------|-----------|--------------|
| `investigate_failure` | `job`, `build` (default `lastBuild`) | Root cause, evidence, fix and confidence for a failed build |
| `folder_health` | `folder` (optional) | Table of failing jobs with likely causes |
| `jenkins_health` | – | Version, queue, offline agents, plugin updates, recommended actions |

### Efficiency

Responses are trimmed before they reach the model: `_class` becomes a short `type`, empty values are
dropped, Jenkins URLs become relative paths, and plugin and node lists are condensed. Job trees and
plugin lists are cached for 60 seconds (the cache is cleared by any change made through the server),
and multi-request tools fetch in parallel (at most 8 requests at a time). Measured on a real
CloudBees CI controller (read-only, median of 3 runs):

| | Before | After |
|---|---|---|
| 15 typical tool calls: response size | 228 KB | **97 KB (−57%)** |
| 15 typical tool calls: total time | 25.6 s | **18.2 s (−29%)** |
| Claude Code answering "why did build X fail?" | 5 turns, 3 tool calls, 87k input tokens, 18 s | **3 turns, 1 tool call, 59k tokens (−32%), 12 s** |

## Requirements

- Python **3.11+** (the MCP SDK requires it). macOS ships 3.9 as `python3`; install a newer one with
  `brew install python@3.12`.
- A Jenkins **username + API token**: in Jenkins, open your user → **Security** → **API Token** →
  **Add new token**. On older Jenkins it's under **Configure**. A public Jenkins that allows anonymous
  read access needs no credentials.
- Network access to Jenkins from your machine (connect the VPN for internal servers).

## Supported Jenkins setups

| Setup | How |
|-------|-----|
| Public Jenkins (anonymous read) | Set only `JENKINS_URL` |
| Self-hosted / cloud Jenkins | `JENKINS_URL` + username + API token |
| CloudBees CI | Use the **controller** URL (e.g. `https://cb.example.com/my-controller`), not Operations Center. Fields some controllers block (`color`, `healthReport`, ...) are skipped automatically and listed in `unavailable_fields` |
| Internal Jenkins behind VPN | Connect the VPN first. Company CAs in your OS trust store are used automatically; otherwise set `JENKINS_CA_BUNDLE` |
| Behind a corporate HTTP proxy | Set `HTTPS_PROXY` (picked up automatically) |

The server runs **locally** on your machine (started by your MCP client), so it can reach anything
your machine can reach. Cloud-hosted MCP connectors cannot reach VPN-only servers.

## Configuration

All settings are environment variables. Set them in your MCP client config, or in a `.env` file in
the directory the server is started from (copy `.env.example`).

| Env var | Required | Default | Description |
|---------|----------|---------|-------------|
| `JENKINS_URL` | ✅ | – | Base URL, e.g. `https://jenkins.example.com` (include any path prefix, e.g. `/jenkins/team`) |
| `JENKINS_USERNAME` | ⚠️ | – | Jenkins username. Set together with the token, or omit both for anonymous |
| `JENKINS_API_TOKEN` | ⚠️ | – | Jenkins API token (not your password) |
| `JENKINS_READ_ONLY` | | `false` | Hide all tools that change Jenkins (**recommended for production**) |
| `JENKINS_TOOLSETS` | | all except `access` | Tool groups and/or presets to load, e.g. `triage` or `all,access` |
| `JENKINS_AUDIT_LOG` | | `~/.jenkins-mcp/audit.jsonl` | Audit log of every tool call that changes Jenkins; `off` keeps it only in the server log |
| `JENKINS_CA_BUNDLE` | | – | Extra CA certificate file (PEM), e.g. your company root CA |
| `JENKINS_VERIFY_SSL` | | `true` | Set `false` to disable TLS verification (last resort) |
| `JENKINS_TIMEOUT` | | `30` | HTTP timeout in seconds |

## Setup in MCP clients

### Claude Code

```bash
claude mcp add jenkins --scope user \
  -e JENKINS_URL=https://jenkins.example.com \
  -e JENKINS_USERNAME=your-username \
  -e JENKINS_API_TOKEN=your-api-token \
  -e JENKINS_READ_ONLY=true \
  -- /absolute/path/to/Jenkins_mcp/.venv/bin/jenkins-mcp
```

- `--scope user` makes it available in every project. Without it, it's only for the current folder.
- `claude mcp list` / `claude mcp get jenkins` show the connection status. Inside a session, `/mcp`
  lists the tools.
- **To change settings** (new token, full access): `claude mcp remove jenkins --scope user`, then
  run `add` again. For write access, read [Turning on write access](#turning-on-write-access-without-read-only) first.

### Claude Desktop, Cursor and other clients

Use the JSON config from [Option B](#option-b-json-config-no-clone-uvx) (config file locations are
listed there). Restart the app after editing the file.

### Multiple Jenkins instances

Add one entry per instance, each with a **unique name** and its own values. For example, prod read-only
and dev with full access:

```json
{
  "mcpServers": {
    "jenkins-prod": {
      "command": "/absolute/path/to/Jenkins_mcp/.venv/bin/jenkins-mcp",
      "env": { "JENKINS_URL": "https://jenkins-prod.example.com", "JENKINS_USERNAME": "me",
               "JENKINS_API_TOKEN": "prod-token", "JENKINS_READ_ONLY": "true" }
    },
    "jenkins-dev": {
      "command": "/absolute/path/to/Jenkins_mcp/.venv/bin/jenkins-mcp",
      "env": { "JENKINS_URL": "https://jenkins-dev.example.com", "JENKINS_USERNAME": "me",
               "JENKINS_API_TOKEN": "dev-token" }
    }
  }
}
```

Both offer the same tool names, so mention the instance in your question ("on jenkins-dev, ...").

### Debug with MCP Inspector

```bash
JENKINS_URL=... JENKINS_USERNAME=... JENKINS_API_TOKEN=... \
  npx @modelcontextprotocol/inspector .venv/bin/jenkins-mcp
```

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `claude mcp list` shows **Failed** | Run `.venv/bin/jenkins-mcp` with the same env vars in a terminal to see the error. Usually a missing `JENKINS_URL`, or only one of username/token set |
| "Cannot reach Jenkins ... check that your VPN is connected" | Connect the VPN, and check that the URL opens in your browser |
| "TLS certificate ... is not trusted" | Install your company CA in the OS trust store, or set `JENKINS_CA_BUNDLE`. `JENKINS_VERIFY_SSL=false` only as a last resort |
| `401` | Wrong username or token, or the token was revoked. Create a new API token |
| `403` | Your Jenkins user lacks that permission (e.g. plugins, credentials and RBAC group changes need admin / group-management rights) |
| `404` | Job or build not found. Nested jobs use `folder/job`, e.g. `team/backend/api` |
| A tool is missing | `JENKINS_READ_ONLY=true` or `JENKINS_TOOLSETS` hides it (`access` must be named explicitly); check `/mcp` |
| `get_job` shows `unavailable_fields` | Your controller blocks those fields (common on CloudBees CI); everything else still works |

## Security

- The API token gives the assistant **the same permissions as your Jenkins user**. Use a dedicated,
  least-privilege account where possible, and `JENKINS_READ_ONLY=true` for production.
- Tools are annotated read / write (✏️) / destructive (🛑), and the server asks the model to confirm
  destructive actions with you.
- **Audit log:** every ✏️/🛑 call is appended to `~/.jenkins-mcp/audit.jsonl` (mode 0600) and to the
  server log: time, tool, Jenkins URL, user, arguments (values of password/token/secret-like keys
  masked, long values such as `config_xml` stored only as length + hash), outcome and duration.
  For example, `tail -f ~/.jenkins-mcp/audit.jsonl` shows what Claude changed.
- Access management is **opt-in** (`access` toolset) and limited to adding/removing members of existing
  RBAC groups; every change is audited and verified.
- `list_credentials` returns IDs and descriptions only; Jenkins never exposes secret values through
  the API. The Groovy script console is not available.
- Secrets live in your MCP client config (e.g. `~/.claude.json`) or `.env`, never in the repo.
  `.env` is git-ignored, and `.env.example` must contain placeholders only. If a token is ever
  committed, **revoke it in Jenkins**: rewriting git history doesn't remove it from GitHub.
- Found a vulnerability? Please report it privately: see [SECURITY.md](SECURITY.md).

## Development

```bash
python3.12 -m venv .venv
.venv/bin/pip install -e ".[dev]" -c requirements-lock.txt   # same versions as CI
.venv/bin/pytest          # tests: a real MCP client talks to the server; Jenkins is mocked with respx
.venv/bin/ruff check .    # lint
```

### Project structure

```
Jenkins_mcp/
├── src/jenkins_mcp/
│   ├── __main__.py          # entry point (`jenkins-mcp` command, stdio)
│   ├── server.py            # create_server(): MCPServer, lifespan, instructions
│   ├── config.py            # settings from JENKINS_* env vars / .env
│   ├── client.py            # async Jenkins REST client, TLS, cache, friendly errors
│   ├── prompts.py           # MCP prompts (slash commands)
│   ├── audit.py             # audit log for write/destructive tools
│   └── tools/               # one module per toolset
│       ├── _common.py       # Registrar, compact output, gather_limited, wait_for_build
│       ├── insights.py      # one-call analysis tools
│       ├── jobs.py          builds.py      pipeline.py
│       ├── queue.py         nodes.py       views.py
│       ├── system.py        plugins.py     credentials.py
│       └── access.py        # opt-in: RBAC group membership
├── tests/                   # client, config, tools, efficiency, audit, demo
├── .github/
│   ├── workflows/ci.yml     # ruff + pytest: Linux 3.11–3.13, macOS, Windows
│   ├── dependabot.yml       # weekly dependency + Actions updates
│   ├── workflows/pr-title.yml  # prefixes PR titles with the description's first line
│   ├── pull_request_template.md
│   └── CODEOWNERS
├── docs/demo/              # setup animations (clone + CLI, JSON config, write access) + generator
├── .env.example
├── requirements-lock.txt        # exact tested dependency versions (pip constraints)
├── CHANGELOG.md  SECURITY.md
└── pyproject.toml
```

### Adding tools

Create `src/jenkins_mcp/tools/<name>.py` with a `register(t: Registrar)` function, decorate each tool
with `@t.read`, `@t.write` or `@t.destructive`, and add the module to `TOOLSETS` in
`tools/__init__.py`. Raise `JenkinsError` for expected failures, so the message reaches the model
(other exceptions are reduced to a generic error). Add a test in `tests/test_tools.py`.

### Contributing

Branch from `jenkins-mcp-main` and open a PR into it. Fill in every section of the
[PR template](.github/pull_request_template.md) (Fixes, Description, Root Cause, Test Case,
Reviewers). The first line of the description is added to the PR title automatically,
e.g. `Fixes: JIRA-123 --> feat: ...`. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
