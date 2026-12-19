"""Server-level tools: version/info, current user, quiet-down and safe restart."""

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

    @t.destructive
    async def quiet_down(ctx: Context, reason: str = "") -> str:
        """Put Jenkins in quiet-down mode: running builds finish, no new builds start.
        Typical before maintenance. Undo with cancel_quiet_down."""
        await jenkins_from(ctx).post("/quietDown", params={"reason": reason} if reason else None)
        return "Jenkins is quieting down; no new builds will start."

    @t.write
    async def cancel_quiet_down(ctx: Context) -> str:
        """Leave quiet-down mode so builds start again."""
        await jenkins_from(ctx).post("/cancelQuietDown")
        return "Quiet-down cancelled; builds can start again."

    @t.destructive
    async def safe_restart(ctx: Context) -> str:
        """Restart Jenkins once running builds finish (needed after some plugin installs).
        Jenkins is unavailable for a while afterwards. Needs admin permission."""
        await jenkins_from(ctx).post("/safeRestart")
        return "Safe restart scheduled: Jenkins restarts when running builds finish."
