"""View tools."""

from urllib.parse import quote

from mcp.server.mcpserver import Context

from jenkins_mcp.tools._common import Registrar, jenkins_from


def register(t: Registrar) -> None:
    @t.read
    async def list_views(ctx: Context) -> list[dict]:
        """List the views (job tabs) defined at the Jenkins root."""
        data = await jenkins_from(ctx).get_json("/", tree="views[name,url]")
        return data.get("views", [])

    @t.read
    async def get_view(ctx: Context, name: str) -> dict:
        """List the jobs in a view, with their status color."""
        return await jenkins_from(ctx).get_json(
            f"/view/{quote(name, safe='')}", tree="name,description,url,jobs[name,url,color]"
        )
