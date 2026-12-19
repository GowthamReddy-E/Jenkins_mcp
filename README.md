# Jenkins MCP Server

An open-source [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server that lets AI assistants (Claude Desktop, Claude Code, Cursor, etc.) talk to **Jenkins**: list jobs, trigger builds, read console logs, and more.

> Status: **early development (v0.1.0)**

## Features (tools)

| Tool | Description |
|------|-------------|
| `list_jobs` | List jobs at root or inside a folder |
| `get_job` | Job details, health, last builds, parameters |
| `trigger_build` | Trigger a build (with optional parameters) |
| `get_build` | Build status/result for a build number or alias (`lastBuild`, …) |
| `get_build_log` | Console output (truncated) |
| `stop_build` | Abort a running build |
| `get_queue` | Items waiting in the build queue |

Nested jobs use slash paths, e.g. `team/backend/api`.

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
│       ├── jobs.py
│       ├── builds.py
│       └── queue.py
├── tests/
├── .github/workflows/ci.yml
└── pyproject.toml
```

## Development

```bash
pytest          # run tests
ruff check .    # lint
```

To add a tool group: create `src/jenkins_mcp/tools/<name>.py` with a `register(mcp)` function and add it to `MODULES` in `tools/__init__.py`.

## Security

Your API token gives the assistant the same permissions as your Jenkins user. Use a dedicated, least-privilege account where possible. Never commit `.env`.

## License

[MIT](LICENSE)
