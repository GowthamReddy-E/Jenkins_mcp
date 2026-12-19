"""Job tools: browse, search, inspect, trigger, enable/disable."""

import re

from mcp.server.mcpserver import Context

from jenkins_mcp.client import JenkinsClient, JenkinsError, job_path
from jenkins_mcp.tools._common import Registrar, jenkins_from, truncate, wait_for_build

JOB_FIELDS = "name,fullName,url,color,_class"


def _nested_tree(depth: int) -> str:
    """tree= expression that walks folders `depth` levels deep."""
    tree = JOB_FIELDS
    for _ in range(depth):
        tree = f"{JOB_FIELDS},jobs[{tree}]"
    return f"jobs[{tree}]"


TREE_CACHE_SECONDS = 60


async def job_tree(client: JenkinsClient, folder: str = "", max_depth: int = 4) -> list[dict]:
    """All items under `folder` (flattened, `max_depth` folder levels), cached briefly because
    walking a large Jenkins is the slowest read."""
    data = await client.get_json(
        job_path(folder) if folder else "/", cache_ttl=TREE_CACHE_SECONDS,
        tree=_nested_tree(max(0, max_depth - 1)),
    )
    return _flatten(data.get("jobs", []))


def _flatten(jobs: list[dict]) -> list[dict]:
    out: list[dict] = []
    for job in jobs:
        children = job.pop("jobs", None)
        out.append(job)
        if children:
            out.extend(_flatten(children))
    return out


def _check_new_name(name: str) -> str:
    if not name or "/" in name or name.strip() != name:
        raise JenkinsError(
            f"Invalid job name {name!r}: no '/', no leading/trailing spaces. "
            "Use the `folder` argument to create inside a folder."
        )
    return name


_XML = {"Content-Type": "application/xml"}

# Some Jenkins setups (e.g. CloudBees CI) reject expensive job fields with:
# "... request with fields [color, healthReport, lastBuild, ...] is not supported"
_BLOCKED_FIELDS_RX = re.compile(r"request with fields \[([^\]]*)\] is not supported")

JOB_DETAIL_FIELDS = [
    "name", "fullName", "url", "description", "buildable", "color", "inQueue",
    "healthReport[description,score]", "lastBuild[number,url]", "lastCompletedBuild[number]",
    "lastSuccessfulBuild[number]", "lastFailedBuild[number]", "lastStableBuild[number]",
    "property[parameterDefinitions[name,type,description,defaultParameterValue[value],choices]]",
]


def register(t: Registrar) -> None:
    @t.read
    async def list_jobs(ctx: Context, folder: str = "") -> list[dict]:
        """List jobs at the Jenkins root, or inside a folder (e.g. 'team/backend')."""
        data = await jenkins_from(ctx).get_json(
            job_path(folder) if folder else "/", tree=f"jobs[{JOB_FIELDS}]"
        )
        return data.get("jobs", [])

    @t.read
    async def search_jobs(ctx: Context, query: str, max_depth: int = 4, limit: int = 50) -> list[dict]:
        """Find jobs whose full name (including folders) contains `query` (case-insensitive).

        Searches up to `max_depth` folder levels. Returned `fullName` values can be passed
        directly to other tools.
        """
        q = query.lower()
        hits = [j for j in await job_tree(jenkins_from(ctx), "", max_depth)
                if q in j.get("fullName", "").lower()]
        return hits[:limit]

    @t.read
    async def get_job(ctx: Context, name: str) -> dict:
        """Get job details: description, health, last builds and build parameters."""
        client = jenkins_from(ctx)
        path = job_path(name)
        try:
            return await client.get_json(path, tree=",".join(JOB_DETAIL_FIELDS))
        except JenkinsError as e:
            m = _BLOCKED_FIELDS_RX.search(e.body) if e.status == 400 else None
            if not m:
                raise
            blocked = {f.strip() for f in m.group(1).split(",")}
        fields = [f for f in JOB_DETAIL_FIELDS if f.split("[", 1)[0] not in blocked]
        data = await client.get_json(path, tree=",".join(fields))
        if "lastBuild" in blocked:  # the build endpoint itself is still allowed
            try:
                data["lastBuild"] = await client.get_json(f"{path}/lastBuild", tree="number,url")
            except JenkinsError:
                data["lastBuild"] = None
        data["unavailable_fields"] = sorted(
            {f.split("[", 1)[0] for f in JOB_DETAIL_FIELDS} & blocked - {"lastBuild"}
        )
        return data

    @t.read
    async def list_job_builds(ctx: Context, name: str, limit: int = 10) -> list[dict]:
        """List the most recent builds of a job with their result, duration and timestamp."""
        data = await jenkins_from(ctx).get_json(
            job_path(name),
            tree=f"builds[number,result,building,timestamp,duration,url]{{0,{max(1, limit)}}}",
        )
        return data.get("builds", [])

    @t.read
    async def get_job_config(ctx: Context, name: str) -> str:
        """Get the job's config.xml (needs Job/ExtendedRead or Configure permission)."""
        return truncate(await jenkins_from(ctx).get_text(f"{job_path(name)}/config.xml"), tail=False)

    @t.write
    async def trigger_build(
        ctx: Context, name: str, parameters: dict[str, str] | None = None,
        wait: bool = False, timeout_seconds: int = 300,
    ) -> dict:
        """Trigger a build, optionally with parameters. Returns the queue item id.

        With `wait=true` it also waits (up to `timeout_seconds`, max 900) for the build to
        finish and returns its result; otherwise use wait_for_build or get_queue_item later.
        """
        client = jenkins_from(ctx)
        if parameters:
            resp = await client.post(f"{job_path(name)}/buildWithParameters", params=parameters)
        else:
            resp = await client.post(f"{job_path(name)}/build")
        location = resp.headers.get("Location", "")
        queue_id = None
        if "/queue/item/" in location:
            queue_id = int(location.rstrip("/").rsplit("/", 1)[-1])
        out = {"job": name, "queued": True, "queue_id": queue_id, "queue_url": location or None}
        if wait and queue_id is not None:
            out["outcome"] = await wait_for_build(ctx, queue_id=queue_id, timeout_seconds=timeout_seconds)
        return out

    @t.write
    async def enable_job(ctx: Context, name: str) -> str:
        """Enable a disabled job."""
        await jenkins_from(ctx).post(f"{job_path(name)}/enable")
        return f"Enabled '{name}'"

    @t.destructive
    async def disable_job(ctx: Context, name: str) -> str:
        """Disable a job so it cannot be built until re-enabled."""
        await jenkins_from(ctx).post(f"{job_path(name)}/disable")
        return f"Disabled '{name}'"


    @t.write
    async def create_job(ctx: Context, name: str, config_xml: str, folder: str = "") -> str:
        """Create a job from a config.xml (tip: copy one from get_job_config and adapt it).
        Use `folder` to create it inside a folder."""
        await jenkins_from(ctx).post(
            f"{job_path(folder)}/createItem", params={"name": _check_new_name(name)},
            content=config_xml.encode(), headers=_XML,
        )
        return f"Created '{folder + '/' if folder else ''}{name}'"

    @t.write
    async def copy_job(ctx: Context, source: str, new_name: str, folder: str = "") -> str:
        """Copy an existing job (full name, e.g. 'team/api') to a new job, optionally in
        another folder. Jenkins may refuse to build an API-made copy until its configuration
        is saved once; if so, pass get_job_config's output to update_job_config."""
        await jenkins_from(ctx).post(
            f"{job_path(folder)}/createItem",
            params={"name": _check_new_name(new_name), "mode": "copy", "from": "/" + source.strip("/")},
        )
        return f"Copied '{source}' to '{folder + '/' if folder else ''}{new_name}'"

    @t.destructive
    async def update_job_config(ctx: Context, name: str, config_xml: str) -> str:
        """Replace a job's config.xml. Overwrites the current configuration: fetch it with
        get_job_config first and change only what is needed."""
        await jenkins_from(ctx).post(
            f"{job_path(name)}/config.xml", content=config_xml.encode(), headers=_XML
        )
        return f"Updated configuration of '{name}'"

    @t.destructive
    async def rename_job(ctx: Context, name: str, new_name: str) -> str:
        """Rename a job (stays in the same folder). Other jobs referencing it by name may break."""
        await jenkins_from(ctx).post(
            f"{job_path(name)}/confirmRename", params={"newName": _check_new_name(new_name)}
        )
        return f"Renamed '{name}' to '{new_name}'"

    @t.destructive
    async def delete_job(ctx: Context, name: str) -> str:
        """Permanently delete a job (or folder) and all its builds. Cannot be undone."""
        await jenkins_from(ctx).post(f"{job_path(name)}/doDelete")
        return f"Deleted '{name}'"
