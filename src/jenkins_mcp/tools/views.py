"""View tools."""

import json
from urllib.parse import quote

from mcp.server.mcpserver import Context

from jenkins_mcp.tools._common import Registrar, jenkins_from


def _view(name: str) -> str:
    return f"/view/{quote(name, safe='')}"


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
            _view(name), tree="name,description,url,jobs[name,url,color]"
        )

    @t.write
    async def create_view(ctx: Context, name: str) -> str:
        """Create an empty list view at the root. Add jobs with add_job_to_view."""
        mode = "hudson.model.ListView"
        await jenkins_from(ctx).post(
            "/createView",
            data={"name": name, "mode": mode, "json": json.dumps({"name": name, "mode": mode})},
        )
        return f"Created view '{name}'"

    @t.write
    async def add_job_to_view(ctx: Context, view: str, job: str) -> str:
        """Add a job (full name) to a list view."""
        await jenkins_from(ctx).post(f"{_view(view)}/addJobToView", params={"name": job})
        return f"Added '{job}' to view '{view}'"

    @t.write
    async def remove_job_from_view(ctx: Context, view: str, job: str) -> str:
        """Remove a job from a list view (the job itself is not deleted)."""
        await jenkins_from(ctx).post(f"{_view(view)}/removeJobFromView", params={"name": job})
        return f"Removed '{job}' from view '{view}'"

    @t.destructive
    async def delete_view(ctx: Context, name: str) -> str:
        """Delete a view. Jobs in it are not deleted."""
        await jenkins_from(ctx).post(f"{_view(name)}/doDelete")
        return f"Deleted view '{name}'"
