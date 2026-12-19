"""Build tools: status, logs, tests, changes, artifacts, pipeline stages, stop/rebuild."""

import re

from mcp.server.mcpserver import Context

from jenkins_mcp.client import JenkinsClient, JenkinsError, job_path
from jenkins_mcp.tools._common import MAX_TEXT_CHARS, Registrar, jenkins_from, truncate


def _build(job: str, number: str | int) -> str:
    return f"{job_path(job)}/{number}"


# Hidden console annotations in the raw log ("ESC[8mha:<base64>ESC[0m"); consoleText strips them.
_CONSOLE_NOTE_RX = re.compile(r"\x1b\[8mha:.*?\x1b\[0m", re.DOTALL)


async def log_tail(client: JenkinsClient, build: str, max_chars: int) -> tuple[str, int] | None:
    """Last part of a build log without downloading all of it (big logs can be tens of MB).
    Returns (text, total_log_bytes), or None when the log is small or Jenkins can't serve a
    partial log, in which case the caller should fetch consoleText instead."""
    try:
        head = await client.head(f"{build}/logText/progressiveText", params={"start": 0})
        size = int(head.headers.get("X-Text-Size") or 0)
    except (JenkinsError, ValueError):
        return None
    window = max_chars * 3 + 65_536  # raw bytes include hidden annotations, so read extra
    if size <= window:
        return None
    resp = await client.get(f"{build}/logText/progressiveText", params={"start": size - window})
    text = _CONSOLE_NOTE_RX.sub("", resp.text).replace("\r\n", "\n")
    return text.split("\n", 1)[-1], size  # drop the partial first line


def register(t: Registrar) -> None:
    @t.read
    async def get_build(ctx: Context, job: str, number: str = "lastBuild") -> dict:
        """Get build status, result, duration, causes and parameters.

        `number` may be a build number or an alias: 'lastBuild', 'lastFailedBuild',
        'lastSuccessfulBuild', 'lastCompletedBuild', 'lastStableBuild'.
        """
        return await jenkins_from(ctx).get_json(
            _build(job, number),
            tree="number,url,result,building,duration,estimatedDuration,timestamp,"
            "displayName,description,builtOn,"
            "actions[causes[shortDescription,userId],parameters[name,value]]",
        )

    @t.read
    async def get_build_log(
        ctx: Context, job: str, number: str = "lastBuild", tail: bool = True,
        max_chars: int = MAX_TEXT_CHARS,
    ) -> str:
        """Get a build's console log, truncated to `max_chars` (end of the log by default).
        For the end of big logs only the needed part is downloaded."""
        client = jenkins_from(ctx)
        build = _build(job, number)
        if tail:
            part = await log_tail(client, build, max_chars)
            if part is not None:
                text, size = part
                return f"...[log is {size:,} bytes; showing the end]...\n" + text[-max_chars:]
        return truncate(await client.get_text(f"{build}/consoleText"), max_chars, tail)

    @t.read
    async def search_build_log(
        ctx: Context, job: str, pattern: str, number: str = "lastBuild",
        context_lines: int = 2, max_matches: int = 30,
    ) -> dict:
        """Search a build's console log with a regex (case-insensitive), returning matching
        lines with surrounding context. Good for finding errors in huge logs,
        e.g. pattern='error|exception|failed'."""
        try:
            rx = re.compile(pattern, re.IGNORECASE)
        except re.error as e:
            raise JenkinsError(f"Invalid regex {pattern!r}: {e}") from e
        lines = (await jenkins_from(ctx).get_text(f"{_build(job, number)}/consoleText")).splitlines()
        matches = []
        for i, line in enumerate(lines):
            if rx.search(line):
                lo, hi = max(0, i - context_lines), min(len(lines), i + context_lines + 1)
                matches.append({"line": i + 1, "text": "\n".join(lines[lo:hi])})
                if len(matches) >= max_matches:
                    break
        return {"total_lines": len(lines), "match_count": len(matches), "matches": matches}

    @t.read
    async def get_test_report(
        ctx: Context, job: str, number: str = "lastBuild", max_failures: int = 50
    ) -> dict:
        """Get the JUnit test summary for a build plus details of failed tests."""
        try:
            data = await jenkins_from(ctx).get_json(
                f"{_build(job, number)}/testReport",
                tree="failCount,passCount,skipCount,duration,"
                "suites[name,cases[className,name,status,duration,errorDetails,errorStackTrace]]",
            )
        except JenkinsError as e:
            if "404" in str(e):
                return {"message": "No test report for this build (no JUnit results published)."}
            raise
        failed = [
            {**c, "errorStackTrace": truncate(c.get("errorStackTrace") or "", 2000, tail=False)}
            for s in data.get("suites", [])
            for c in s.get("cases", [])
            if c.get("status") in ("FAILED", "REGRESSION")
        ]
        return {
            "passCount": data.get("passCount"),
            "failCount": data.get("failCount"),
            "skipCount": data.get("skipCount"),
            "duration": data.get("duration"),
            "failed_tests": failed[:max_failures],
        }

    @t.read
    async def get_build_changes(ctx: Context, job: str, number: str = "lastBuild") -> list[dict]:
        """List the SCM commits (id, author, message) included in a build."""
        items = "items[commitId,msg,author[fullName],timestamp,affectedPaths]"
        data = await jenkins_from(ctx).get_json(
            _build(job, number), tree=f"changeSet[{items}],changeSets[{items}]"
        )
        sets = data.get("changeSets") or ([data["changeSet"]] if data.get("changeSet") else [])
        return [item for s in sets for item in s.get("items", [])]

    @t.read
    async def list_build_artifacts(ctx: Context, job: str, number: str = "lastBuild") -> list[dict]:
        """List artifacts archived by a build."""
        data = await jenkins_from(ctx).get_json(
            _build(job, number), tree="url,artifacts[fileName,relativePath]"
        )
        base = data.get("url", "")
        return [
            {**a, "url": f"{base}artifact/{a['relativePath']}"} for a in data.get("artifacts", [])
        ]

    @t.read
    async def get_build_artifact(
        ctx: Context, job: str, path: str, number: str = "lastBuild",
        max_chars: int = MAX_TEXT_CHARS,
    ) -> str:
        """Read a text artifact (e.g. a report or log file) by its relativePath."""
        resp = await jenkins_from(ctx).get(f"{_build(job, number)}/artifact/{path.lstrip('/')}")
        if b"\x00" in resp.content[:8000]:
            return f"'{path}' looks like a binary file ({len(resp.content)} bytes); not shown."
        return truncate(resp.text, max_chars, tail=False)

    @t.read
    async def get_pipeline_stages(ctx: Context, job: str, number: str = "lastBuild") -> dict:
        """Get the stages of a Pipeline build with status and duration (needs the
        Pipeline Stage View plugin, installed by default on most Jenkins)."""
        try:
            data = await jenkins_from(ctx).get(f"{_build(job, number)}/wfapi/describe")
        except JenkinsError as e:
            if "404" in str(e):
                return {"message": "No stage data: not a Pipeline build, or the Pipeline "
                        "Stage View plugin is not installed."}
            raise
        d = data.json()
        return {
            "name": d.get("name"),
            "status": d.get("status"),
            "durationMillis": d.get("durationMillis"),
            "stages": [
                {k: s.get(k) for k in ("id", "name", "status", "durationMillis")}
                | ({"error": s["error"]} if s.get("error") else {})
                for s in d.get("stages", [])
            ],
        }

    @t.destructive
    async def stop_build(ctx: Context, job: str, number: int) -> str:
        """Abort a running build."""
        await jenkins_from(ctx).post(f"{_build(job, number)}/stop")
        return f"Stop requested for {job} #{number}"

    @t.write
    async def rebuild(ctx: Context, job: str, number: str = "lastBuild") -> dict:
        """Re-run a build with the same parameters it originally used."""
        client = jenkins_from(ctx)
        data = await client.get_json(_build(job, number), tree="number,actions[parameters[name,value]]")
        params = {
            p["name"]: str(p.get("value", ""))
            for a in data.get("actions", []) if a
            for p in a.get("parameters", []) or []
        }
        path = f"{job_path(job)}/buildWithParameters" if params else f"{job_path(job)}/build"
        resp = await client.post(path, params=params or None)
        return {
            "job": job, "rebuilt_from": data.get("number"), "parameters": params,
            "queue_url": resp.headers.get("Location"),
        }
