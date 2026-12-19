"""Node (agent) tools."""

from urllib.parse import quote

from mcp.server.mcpserver import Context

from jenkins_mcp.tools._common import Registrar, jenkins_from


def _node(name: str) -> str:
    return f"/computer/{quote(name, safe='()')}"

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
            _node(name),
            tree=f"{NODE_FIELDS},executors[idle,progress,currentExecutable[url,fullDisplayName]]",
        )

    async def _temporarily_offline(ctx: Context, name: str) -> bool:
        data = await jenkins_from(ctx).get_json(_node(name), tree="temporarilyOffline")
        return bool(data.get("temporarilyOffline"))

    @t.destructive
    async def take_node_offline(ctx: Context, name: str, reason: str = "") -> str:
        """Mark a node temporarily offline so it takes no new builds (running builds finish)."""
        if await _temporarily_offline(ctx, name):
            return f"Node '{name}' is already offline"
        await jenkins_from(ctx).post(f"{_node(name)}/toggleOffline", params={"offlineMessage": reason})
        return f"Node '{name}' is now offline" + (f" ({reason})" if reason else "")

    @t.write
    async def bring_node_online(ctx: Context, name: str) -> str:
        """Bring a temporarily-offline node back online."""
        if not await _temporarily_offline(ctx, name):
            return f"Node '{name}' is not marked offline"
        await jenkins_from(ctx).post(f"{_node(name)}/toggleOffline")
        return f"Node '{name}' is back online"
