"""Tool modules. Each module exposes `register(t: Registrar)`; add new ones to MODULES."""

from mcp.server.mcpserver import MCPServer

from jenkins_mcp.tools import builds, jobs, nodes, plugins, queue, system, views
from jenkins_mcp.tools._common import Registrar

MODULES = [jobs, builds, queue, nodes, views, system, plugins]


def register_all(mcp: MCPServer, read_only: bool = False) -> None:
    t = Registrar(mcp, read_only)
    for module in MODULES:
        module.register(t)
