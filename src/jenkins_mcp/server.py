"""MCP server definition: creates the MCPServer app and registers all tools."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from mcp.server.mcpserver import MCPServer

from jenkins_mcp import __version__
from jenkins_mcp.audit import AuditLog
from jenkins_mcp.client import JenkinsClient
from jenkins_mcp.config import Settings, get_settings
from jenkins_mcp.prompts import register_prompts
from jenkins_mcp.tools import register_all


@dataclass
class AppContext:
    jenkins: JenkinsClient


def create_server(settings: Settings | None = None) -> MCPServer:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_: MCPServer) -> AsyncIterator[AppContext]:
        client = JenkinsClient(settings)
        try:
            yield AppContext(jenkins=client)
        finally:
            await client.close()

    mcp = MCPServer(
        "jenkins",
        version=__version__,
        instructions=(
            "Tools for a Jenkins server. Jobs inside folders are addressed with slash paths, "
            "e.g. 'team/backend/api'. Build numbers also accept aliases such as 'lastBuild', "
            "'lastFailedBuild' and 'lastSuccessfulBuild'. Prefer the one-call insight tools: "
            "analyze_build_failure for 'why did it fail?', compare_builds for 'what changed?', "
            "list_failing_jobs for 'what is broken?', wait_for_build (or trigger_build with "
            "wait=true) to get a build's result. Use the detailed tools only to dig deeper. "
            "Tools marked destructive (approving inputs, deleting jobs, restarting Jenkins, ...) "
            "should be confirmed with the user first."
        ),
        lifespan=lifespan,
    )
    toolsets = settings.toolset_list
    audit = AuditLog(settings.audit_log, settings.url, settings.username)
    register_all(mcp, read_only=settings.read_only, toolsets=toolsets, audit=audit)
    if not toolsets or "insights" in toolsets:  # the prompts rely on the insight tools
        register_prompts(mcp)
    return mcp
