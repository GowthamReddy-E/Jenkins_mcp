"""Pipeline tools: pending `input` approvals, per-stage logs, multibranch scans."""

import html
import json
import re

from mcp.server.mcpserver import Context

from jenkins_mcp.client import JenkinsClient, JenkinsError, job_path
from jenkins_mcp.tools._common import (
    MAX_TEXT_CHARS,
    Registrar,
    gather_limited,
    jenkins_from,
    truncate,
)

_ID_RX = re.compile(r"^[A-Za-z0-9_.-]+$")


def _strip_html(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text or ""))


async def stage_log_text(client: JenkinsClient, build: str, stage_id: str) -> tuple[dict, str]:
    """Return (stage description, plain-text log of all its steps). Step logs are fetched in
    parallel."""
    if not _ID_RX.match(stage_id):
        raise JenkinsError(f"Invalid stage id {stage_id!r}")
    desc = (await client.get(f"{build}/execution/node/{stage_id}/wfapi/describe")).json()
    nodes = desc.get("stageFlowNodes", [])[:50]
    logs = await gather_limited(
        client.get(f"{build}/execution/node/{n['id']}/wfapi/log") for n in nodes
    )
    parts = [f"Stage: {desc.get('name')} [{desc.get('status')}]"]
    for node, resp in zip(nodes, logs, strict=True):
        text = _strip_html(resp.json().get("text", "")).rstrip()
        if text:
            step = node.get("parameterDescription") or node.get("name")
            parts.append(f"--- {step} [{node.get('status')}]\n{text}")
    return desc, "\n".join(parts)


def register(t: Registrar) -> None:
    @t.read
    async def get_pending_inputs(ctx: Context, job: str, number: str = "lastBuild") -> list[dict]:
        """List `input` steps a running Pipeline build is waiting on (e.g. "Deploy to prod?"),
        with their id, message and parameters. Use submit_input to approve or abort."""
        resp = await jenkins_from(ctx).get(f"{job_path(job)}/{number}/wfapi/pendingInputActions")
        return [
            {"id": i.get("id"), "message": i.get("message"), "proceedText": i.get("proceedText"),
             "parameters": [
                 {"name": p.get("name"), "type": p.get("type"),
                  "default": (p.get("definition") or {}).get("defaultVal"),
                  "description": p.get("description")}
                 for p in i.get("inputs", [])
             ]}
            for i in resp.json()
        ]

    @t.destructive
    async def submit_input(
        ctx: Context, job: str, number: int, input_id: str, approve: bool,
        parameters: dict[str, str] | None = None,
    ) -> str:
        """Approve (proceed) or abort a pending Pipeline `input` step. Approving can trigger
        deployments, so confirm with the user first. `input_id` comes from get_pending_inputs."""
        if not _ID_RX.match(input_id):
            raise JenkinsError(f"Invalid input id {input_id!r}")
        client = jenkins_from(ctx)
        base = f"{job_path(job)}/{number}/input/{input_id}"
        if not approve:
            await client.post(f"{base}/abort")
            return f"Aborted input '{input_id}' on {job} #{number}"
        if parameters:
            payload = {"parameter": [{"name": k, "value": v} for k, v in parameters.items()]}
            await client.post(f"{base}/submit", data={"json": json.dumps(payload), "proceed": "Proceed"})
        else:
            await client.post(f"{base}/proceedEmpty")
        return f"Approved input '{input_id}' on {job} #{number}"

    @t.read
    async def get_stage_log(
        ctx: Context, job: str, stage_id: str, number: str = "lastBuild",
        max_chars: int = MAX_TEXT_CHARS,
    ) -> str:
        """Get the log of one Pipeline stage (stage ids come from get_pipeline_stages).
        Much smaller than the full console log when only one stage failed."""
        _, text = await stage_log_text(jenkins_from(ctx), f"{job_path(job)}/{number}", stage_id)
        return truncate(text, max_chars)

    @t.write
    async def scan_multibranch(ctx: Context, name: str) -> str:
        """Start a branch/PR scan ("Scan Multibranch Pipeline Now") of a multibranch job or
        organization folder. Its branches and PRs are listed with list_jobs(folder=name)."""
        await jenkins_from(ctx).post(f"{job_path(name)}/build", params={"delay": "0"})
        return f"Scan started for '{name}'. Follow it with get_scan_log."

    @t.read
    async def get_scan_log(ctx: Context, name: str, max_chars: int = MAX_TEXT_CHARS) -> str:
        """Get the latest branch-indexing (scan) log of a multibranch job or organization folder."""
        return truncate(await jenkins_from(ctx).get_text(f"{job_path(name)}/indexing/consoleText"), max_chars)
