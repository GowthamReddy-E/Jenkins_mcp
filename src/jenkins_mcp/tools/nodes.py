"""Node (agent) tools."""

from urllib.parse import quote

from mcp.server.mcpserver import Context

from jenkins_mcp.tools._common import Registrar, jenkins_from

NODE_FIELDS = (
    "displayName,offline,offlineCauseReason,temporarilyOffline,idle,numExecutors,"
    "assignedLabels[name]"
)


def register(t: Registrar) -> None:
    @t.read
    async def list_nodes(ctx: Context) -> dict:
        """List build nodes/agents with online status, executors and labels."""
        data = await jenkins_from(ctx).get_json(
            "/computer", tree=f"busyExecutors,totalExecutors,computer[{NODE_FIELDS}]"
        )
        return {
            "busyExecutors": data.get("busyExecutors"),
            "totalExecutors": data.get("totalExecutors"),
            "nodes": data.get("computer", []),
        }

    @t.read
    async def get_node(ctx: Context, name: str) -> dict:
        """Get one node's details, including what each executor is currently building.
        The controller node is called '(built-in)' (or '(master)' on older Jenkins)."""
        return await jenkins_from(ctx).get_json(
            f"/computer/{quote(name, safe='()')}",
            tree=f"{NODE_FIELDS},executors[idle,progress,currentExecutable[url,fullDisplayName]]",
        )
