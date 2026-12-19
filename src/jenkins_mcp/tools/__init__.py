"""Tool modules. Each module exposes `register(t: Registrar)`; add new ones to TOOLSETS."""

from mcp.server.mcpserver import MCPServer

from jenkins_mcp.audit import AuditLog
from jenkins_mcp.tools import (
    access,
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
    "access": access,
}

# Toolsets that are only loaded when named explicitly in JENKINS_TOOLSETS (e.g. "triage,access"):
# managing who has access is too sensitive to come with the default set.
OPT_IN = {"access"}


# Presets usable in JENKINS_TOOLSETS (can be mixed with group names)
PRESETS = {
    "triage": ["insights", "jobs", "builds", "pipeline", "queue"],
    "ops": ["insights", "jobs", "queue", "nodes", "system", "plugins"],
    "all": [name for name in TOOLSETS if name not in OPT_IN],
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
        if (name in toolsets) if toolsets else (name not in OPT_IN):
            module.register(t)
