"""Tool modules. Each module exposes `register(t: Registrar)`; add new ones to TOOLSETS."""

from mcp.server.mcpserver import MCPServer

from jenkins_mcp.audit import AuditLog
from jenkins_mcp.tools import (
    builds,
    credentials,
    insights,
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
    "insights": insights,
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


# Presets usable in JENKINS_TOOLSETS (can be mixed with group names)
PRESETS = {
    "triage": ["insights", "jobs", "builds", "pipeline", "queue"],
    "ops": ["insights", "jobs", "queue", "nodes", "system", "plugins"],
    "all": list(TOOLSETS),
}


def expand_toolsets(names: list[str]) -> list[str]:
    """Expand presets ('triage') into group names, keeping order and dropping duplicates."""
    out: list[str] = []
    for n in names:
        for g in PRESETS.get(n, [n]):
            if g not in out:
                out.append(g)
    return out


def register_all(
    mcp: MCPServer, read_only: bool = False, toolsets: list[str] | None = None,
    audit: AuditLog | None = None,
) -> None:
    t = Registrar(mcp, read_only, audit)
    for name, module in TOOLSETS.items():
        if not toolsets or name in toolsets:
            module.register(t)
