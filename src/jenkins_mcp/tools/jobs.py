"""Job-related tools."""

from mcp.server.mcpserver import Context, MCPServer

from jenkins_mcp.client import job_path


def register(mcp: MCPServer) -> None:
    from jenkins_mcp.tools import jenkins_from

    @mcp.tool()
    async def list_jobs(ctx: Context, folder: str = "") -> list[dict]:
        """List jobs at the Jenkins root, or inside a folder (e.g. 'team/backend')."""
        data = await jenkins_from(ctx).get_json(
            job_path(folder) if folder else "/", tree="jobs[name,url,color,_class]"
        )
        return data.get("jobs", [])

    @mcp.tool()
    async def get_job(ctx: Context, name: str) -> dict:
        """Get details for a job, including its last builds and health. Use 'folder/job' for nested jobs."""
        return await jenkins_from(ctx).get_json(
            job_path(name),
            tree="name,url,description,buildable,color,healthReport[description,score],"
            "lastBuild[number,url],lastSuccessfulBuild[number],lastFailedBuild[number],"
            "property[parameterDefinitions[name,type,defaultParameterValue[value]]]",
        )

    @mcp.tool()
    async def trigger_build(ctx: Context, name: str, parameters: dict[str, str] | None = None) -> str:
        """Trigger a build for a job, optionally with build parameters."""
        client = jenkins_from(ctx)
        if parameters:
            resp = await client.post(f"{job_path(name)}/buildWithParameters", params=parameters)
        else:
            resp = await client.post(f"{job_path(name)}/build")
        queue_url = resp.headers.get("Location", "")
        return f"Build queued for '{name}'. Queue item: {queue_url or 'unknown'}"
