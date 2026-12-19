"""MCP server definition: creates the MCPServer app and registers all tools."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from mcp.server.mcpserver import MCPServer

from jenkins_mcp import __version__
from jenkins_mcp.client import JenkinsClient
from jenkins_mcp.config import get_settings
from jenkins_mcp.tools import register_all


@dataclass
class AppContext:
    jenkins: JenkinsClient


@asynccontextmanager
async def lifespan(_: MCPServer) -> AsyncIterator[AppContext]:
    client = JenkinsClient(get_settings())
    try:
        yield AppContext(jenkins=client)
    finally:
        await client.close()


mcp = MCPServer("jenkins", version=__version__, lifespan=lifespan)
register_all(mcp)
