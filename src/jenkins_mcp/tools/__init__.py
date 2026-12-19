"""Tool modules. Each module exposes `register(mcp)`; add new ones to MODULES."""

from mcp.server.mcpserver import Context, MCPServer

from jenkins_mcp.client import JenkinsClient
from jenkins_mcp.tools import builds, jobs, queue

MODULES = [jobs, builds, queue]


def register_all(mcp: MCPServer) -> None:
    for module in MODULES:
        module.register(mcp)


def jenkins_from(ctx: Context) -> JenkinsClient:
    """Fetch the shared JenkinsClient from the server lifespan context."""
    return ctx.request_context.lifespan_context.jenkins
