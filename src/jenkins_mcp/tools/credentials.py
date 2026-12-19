"""Credential tools: list credential IDs and metadata only. Secret values are never returned
(the Jenkins API does not expose them)."""

from mcp.server.mcpserver import Context

from jenkins_mcp.client import job_path
from jenkins_mcp.tools._common import Registrar, jenkins_from


def register(t: Registrar) -> None:
    @t.read
    async def list_credentials(ctx: Context, folder: str = "") -> list[dict]:
        """List credential IDs, types and descriptions in the global store, or in a folder's
        store (`folder='team/backend'`). Useful to find the right credentialsId for a job.
        Needs the Credentials plugin and Credentials/View permission."""
        store = f"{job_path(folder)}/credentials/store/folder" if folder else "/credentials/store/system"
        data = await jenkins_from(ctx).get_json(
            f"{store}/domain/_", tree="credentials[id,typeName,displayName,description]"
        )
        return data.get("credentials", [])
