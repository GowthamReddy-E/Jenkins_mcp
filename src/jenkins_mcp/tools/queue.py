"""Build-queue tools."""

from mcp.server.mcpserver import Context, MCPServer


def register(mcp: MCPServer) -> None:
    from jenkins_mcp.tools import jenkins_from

    @mcp.tool()
    async def get_queue(ctx: Context) -> list[dict]:
        """List items currently waiting in the Jenkins build queue."""
        data = await jenkins_from(ctx).get_json(
            "/queue", tree="items[id,why,inQueueSince,stuck,task[name,url]]"
        )
        return data.get("items", [])
