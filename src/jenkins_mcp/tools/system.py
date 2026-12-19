"""Server-level tools: version/info, current user."""

from mcp.server.mcpserver import Context

from jenkins_mcp.tools._common import Registrar, jenkins_from


def register(t: Registrar) -> None:
    @t.read
    async def get_server_info(ctx: Context) -> dict:
        """Get Jenkins version, mode, executors and whether it is shutting down.
        Also a quick connectivity/credentials check."""
        resp = await jenkins_from(ctx).get(
            "/api/json", params={"tree": "mode,nodeDescription,numExecutors,quietingDown,useSecurity"}
        )
        return {"version": resp.headers.get("X-Jenkins"), **resp.json()}

    @t.read
    async def whoami(ctx: Context) -> dict:
        """Show which Jenkins user the server is connected as, and its authorities."""
        return await jenkins_from(ctx).get_json("/whoAmI")
