"""Build-queue tools."""

from mcp.server.mcpserver import Context

from jenkins_mcp.tools._common import Registrar, jenkins_from


def register(t: Registrar) -> None:
    @t.read
    async def get_queue(ctx: Context) -> list[dict]:
        """List items waiting in the build queue, with the reason they are waiting."""
        data = await jenkins_from(ctx).get_json(
            "/queue", tree="items[id,why,inQueueSince,stuck,blocked,buildable,task[name,url]]"
        )
        return data.get("items", [])

    @t.read
    async def get_queue_item(ctx: Context, queue_id: int) -> dict:
        """Get a queue item, e.g. one returned by trigger_build. Once the build has started,
        `executable` contains its build number and URL."""
        return await jenkins_from(ctx).get_json(
            f"/queue/item/{queue_id}",
            tree="id,why,cancelled,blocked,stuck,inQueueSince,task[name,url],executable[number,url]",
        )

    @t.destructive
    async def cancel_queue_item(ctx: Context, queue_id: int) -> str:
        """Remove a waiting item from the build queue."""
        await jenkins_from(ctx).post("/queue/cancelItem", params={"id": queue_id},
                                     follow_redirects=False)
        return f"Cancelled queue item {queue_id}"
