"""Tool modules. Each module exposes `register(t: Registrar)`; add new ones to TOOLSETS."""

from mcp.server.mcpserver import MCPServer

from jenkins_mcp.tools import (
    builds,
    credentials,
    jobs,
    nodes,
    pipeline,
    plugins,
    queue,
    system,
    views,
)
from jenkins_mcp.tools._common import Registrar

# Toolset name (used in JENKINS_TOOLSETS) -> module
TOOLSETS = {
    "jobs": jobs,
    "builds": builds,
    "pipeline": pipeline,
    "queue": queue,
    "nodes": nodes,
    "views": views,
    "system": system,
    "plugins": plugins,
    "credentials": credentials,
}


def register_all(
    mcp: MCPServer, read_only: bool = False, toolsets: list[str] | None = None
) -> None:
    t = Registrar(mcp, read_only)
    for name, module in TOOLSETS.items():
        if not toolsets or name in toolsets:
            module.register(t)
