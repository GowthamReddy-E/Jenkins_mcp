"""Build-related tools."""

from mcp.server.mcpserver import Context, MCPServer

from jenkins_mcp.client import job_path

MAX_LOG_CHARS = 20_000


def register(mcp: MCPServer) -> None:
    from jenkins_mcp.tools import jenkins_from

    @mcp.tool()
    async def get_build(ctx: Context, job: str, number: str = "lastBuild") -> dict:
        """Get build status/result. `number` may be a build number or 'lastBuild', 'lastFailedBuild', etc."""
        return await jenkins_from(ctx).get_json(
            f"{job_path(job)}/{number}",
            tree="number,url,result,building,duration,timestamp,displayName,"
            "actions[causes[shortDescription]]",
        )

    @mcp.tool()
    async def get_build_log(ctx: Context, job: str, number: str = "lastBuild", tail: bool = True) -> str:
        """Get the console log of a build (truncated to the last/first 20k chars)."""
        text = await jenkins_from(ctx).get_text(f"{job_path(job)}/{number}/consoleText")
        if len(text) <= MAX_LOG_CHARS:
            return text
        return ("...[truncated]...\n" + text[-MAX_LOG_CHARS:]) if tail else (
            text[:MAX_LOG_CHARS] + "\n...[truncated]..."
        )

    @mcp.tool()
    async def stop_build(ctx: Context, job: str, number: int) -> str:
        """Abort a running build."""
        await jenkins_from(ctx).post(f"{job_path(job)}/{number}/stop")
        return f"Stop requested for {job} #{number}"
