"""MCP server definition: creates the MCPServer app and registers all tools."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from mcp.server.mcpserver import MCPServer

from jenkins_mcp import __version__
from jenkins_mcp.client import JenkinsClient
from jenkins_mcp.config import Settings, get_settings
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
            "'lastFailedBuild' and 'lastSuccessfulBuild'. To investigate a failure, start with "
            "get_build, then get_test_report / get_pipeline_stages / get_stage_log / "
            "search_build_log. Tools marked destructive (approving inputs, deleting jobs, "
            "restarting Jenkins, ...) should be confirmed with the user first."
        ),
        lifespan=lifespan,
    )
    register_all(mcp, read_only=settings.read_only, toolsets=settings.toolset_list)
    return mcp
