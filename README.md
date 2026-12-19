# Jenkins MCP Server

An open-source [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server that lets AI assistants (Claude Desktop, Claude Code, Cursor, etc.) talk to **Jenkins**: list jobs, trigger builds, read console logs, and more.

> Status: **early development (v0.1.0)**

## Features (tools)

53 tools in 9 groups. ✏️ marks tools that change Jenkins; 🛑 marks destructive ones. MCP clients use
these annotations to ask for confirmation.

- `JENKINS_READ_ONLY=true` hides every ✏️/🛑 tool (28 read-only tools remain).
- `JENKINS_TOOLSETS=jobs,builds,pipeline` loads only the groups you need, which keeps the tool list
  small for the model. Groups: `jobs`, `builds`, `pipeline`, `queue`, `nodes`, `views`, `system`,
  `plugins`, `credentials`.

Not included on purpose: the Groovy script console. It gives full control of the Jenkins controller.

**Jobs**
| Tool | Description |
|------|-------------|
| `list_jobs` | List jobs at root or inside a folder |
| `search_jobs` | Find jobs by name across nested folders |
| `get_job` | Job details, health, last builds, parameters |
| `list_job_builds` | Recent builds with result and duration |
| `get_job_config` | The job's `config.xml` |
| `trigger_build` ✏️ | Trigger a build (with optional parameters); returns the queue id |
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

## Requirements

- Python **3.10+**
- A Jenkins user + [API token](https://www.jenkins.io/doc/book/using/using-credentials/) (`<JENKINS_URL>/user/<you>/configure` → *API Token*), **or** nothing at all for a public Jenkins that allows anonymous read access

## Supported Jenkins setups

| Setup | How |
|-------|-----|
| Public Jenkins (anonymous read) | Set only `JENKINS_URL` |
| Self-hosted / cloud Jenkins | `JENKINS_URL` + username + API token |
| CloudBees CI | Use the **controller** URL (e.g. `https://cb.example.com/my-controller`), not Operations Center |
| Internal Jenkins behind VPN | Connect the VPN first. Company CAs in your OS trust store are used automatically; otherwise set `JENKINS_CA_BUNDLE` |
| Behind a corporate HTTP proxy | Set `HTTPS_PROXY` (picked up automatically) |

The server runs locally on your machine, so it can reach anything your machine can reach.
Cloud-hosted MCP connectors cannot reach VPN-only servers.

## Installation

```bash
git clone https://github.com/GowthamReddy-E/Jenkins_mcp.git
cd Jenkins_mcp
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # then edit with your Jenkins details
```

## Configuration

| Env var | Required | Default | Description |
|---------|----------|---------|-------------|
| `JENKINS_URL` | ✅ | – | Base URL, e.g. `https://jenkins.example.com` |
| `JENKINS_USERNAME` | ⚠️ | – | Jenkins username. Set together with the token, or omit both for anonymous |
| `JENKINS_API_TOKEN` | ⚠️ | – | Jenkins API token |
| `JENKINS_CA_BUNDLE` | | – | Extra CA certificate file (PEM), e.g. your company root CA |
| `JENKINS_VERIFY_SSL` | | `true` | Set `false` to disable TLS verification (last resort) |
| `JENKINS_TIMEOUT` | | `30` | HTTP timeout in seconds |
| `JENKINS_READ_ONLY` | | `false` | Hide all tools that change Jenkins (recommended for production) |
| `JENKINS_TOOLSETS` | | all | Comma-separated tool groups to load, e.g. `jobs,builds,pipeline` |

## Usage

### Claude Desktop / any MCP client

Add to your MCP client config (e.g. `claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "jenkins": {
      "command": "/absolute/path/to/Jenkins_mcp/.venv/bin/jenkins-mcp",
      "env": {
        "JENKINS_URL": "https://jenkins.example.com",
        "JENKINS_USERNAME": "your-username",
        "JENKINS_API_TOKEN": "your-api-token"
      }
    }
  }
}
```

### Claude Code

```bash
claude mcp add jenkins \
  -e JENKINS_URL=https://jenkins.example.com \
  -e JENKINS_USERNAME=you -e JENKINS_API_TOKEN=xxx \
  -- /absolute/path/to/Jenkins_mcp/.venv/bin/jenkins-mcp
```

### Debug with MCP Inspector

```bash
npx @modelcontextprotocol/inspector .venv/bin/jenkins-mcp
```

## Project structure

```
Jenkins_mcp/
├── src/jenkins_mcp/
│   ├── __main__.py      # entry point (jenkins-mcp command)
│   ├── server.py        # MCPServer app + lifespan (shared HTTP client)
│   ├── config.py        # env-based settings
│   ├── client.py        # async Jenkins REST client
│   └── tools/           # one module per tool group
│       ├── _common.py   # Registrar (read/write/destructive), shared helpers
│       ├── jobs.py
│       ├── pipeline.py
│       ├── builds.py
│       ├── queue.py
│       ├── nodes.py
│       ├── views.py
│       ├── system.py
│       ├── plugins.py
│       └── credentials.py
├── tests/
├── .github/workflows/ci.yml
└── pyproject.toml
```

## Development

```bash
pytest          # run tests
ruff check .    # lint
```

To add a tool group: create `src/jenkins_mcp/tools/<name>.py` with a `register(t: Registrar)` function, decorate tools with `@t.read`, `@t.write` or `@t.destructive`, and add the module to `TOOLSETS` in `tools/__init__.py`. Raise `JenkinsError` for expected failures so the message reaches the model.

## Security

Your API token gives the assistant the same permissions as your Jenkins user. Use a dedicated, least-privilege account where possible, and set `JENKINS_READ_ONLY=true` for production instances. Never commit `.env`.

## License

[MIT](LICENSE)
