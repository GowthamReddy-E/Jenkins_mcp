"""Insight tools: answer common questions in one call by combining several Jenkins requests
server-side (fewer round trips and tokens than chaining the basic tools)."""

from __future__ import annotations

import re
from typing import Any

from mcp.server.mcpserver import Context

from jenkins_mcp.client import JenkinsClient, JenkinsError, job_path
from jenkins_mcp.tools._common import Registrar, gather_limited, jenkins_from
from jenkins_mcp.tools._common import wait_for_build as wait_until_done
from jenkins_mcp.tools.builds import log_tail
from jenkins_mcp.tools.jobs import job_tree
from jenkins_mcp.tools.pipeline import stage_log_text

ERROR_RX = re.compile(
    r"\w*(error|exception)\b"  # also AssertionError, NullPointerException, ...
    r"|\b(fatal|fail(ed|ure)?|denied|refused|not found|no such|timed? ?out|cannot|could not|"
    r"unable to|traceback|panic|killed|exit (code|status) [1-9]\d*)\b",
    re.IGNORECASE,
)
_CHANGE_ITEMS = "items[commitId,msg,author[fullName]]"
_BUILD_TREE = (
    "number,result,building,duration,timestamp,builtOn,url,"
    "actions[causes[shortDescription],parameters[name,value]],"
    f"changeSet[{_CHANGE_ITEMS}],changeSets[{_CHANGE_ITEMS}]"
)
_FAILED_STATES = ("FAILED", "UNSTABLE", "ABORTED", "NOT_EXECUTED")
ANALYZE_LOG_CHARS = 200_000  # end of the console log scanned for freestyle failures
# Lines that look like errors but carry no information: headers added by stage_log_text
# ("Stage: Test [FAILED]", "--- sh [FAILED]") and Jenkins' closing "Finished: FAILURE" line.
_STAGE_HEADER_RX = re.compile(r"^(Stage: .*|--- .*) \[[A-Z_]+\]$|^Finished: [A-Z_]+$")


def _params(build: dict) -> dict[str, Any]:
    return {p["name"]: p.get("value") for a in build.get("actions", []) if a
            for p in a.get("parameters", []) or [] if "name" in p}


def _causes(build: dict) -> list[str]:
    return [c["shortDescription"] for a in build.get("actions", []) if a
            for c in a.get("causes", []) or [] if c.get("shortDescription")]


def _commits(build: dict, limit: int = 10) -> list[dict]:
    sets = build.get("changeSets") or ([build["changeSet"]] if build.get("changeSet") else [])
    return [
        {"commit": (i.get("commitId") or "")[:12], "author": (i.get("author") or {}).get("fullName"),
         "msg": (i.get("msg") or "").strip()[:200]}
        for s in sets for i in s.get("items", [])
    ][:limit]


def error_lines(text: str, max_lines: int = 20) -> list[dict]:
    """The last `max_lines` distinct log lines that look like errors, with line numbers."""
    seen: set[str] = set()
    hits: list[dict] = []
    for i, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if s and ERROR_RX.search(s) and s not in seen and not _STAGE_HEADER_RX.match(s):
            seen.add(s)
            hits.append({"line": i, "text": s[:300]})
    return hits[-max_lines:]


async def _optional(coro, *missing_statuses: int) -> Any:
    """Await a request; return None if Jenkins answers with one of `missing_statuses`
    (e.g. 404 when a plugin feature does not exist for this build)."""
    try:
        return await coro
    except JenkinsError as e:
        if e.status in missing_statuses:
            return None
        raise


async def _failed_tests(client: JenkinsClient, build: str, limit: int = 10) -> dict | None:
    data = await _optional(client.get_json(
        f"{build}/testReport",
        tree="failCount,passCount,skipCount,suites[cases[className,name,status,errorDetails]]",
    ), 404)
    if data is None:
        return None
    failed = [
        {"test": f"{c.get('className')}.{c.get('name')}",
         "error": (c.get("errorDetails") or "")[:300]}
        for s in data.get("suites", []) for c in s.get("cases", [])
        if c.get("status") in ("FAILED", "REGRESSION")
    ]
    return {"failCount": data.get("failCount"), "passCount": data.get("passCount"),
            "skipCount": data.get("skipCount"), "failed": failed[:limit]}


def _status(color: str | None) -> str | None:
    c = (color or "").removesuffix("_anime")
    return {"red": "failing", "yellow": "unstable", "aborted": "aborted"}.get(c)


def register(t: Registrar) -> None:
    @t.read
    async def analyze_build_failure(
        ctx: Context, job: str, number: str = "lastBuild", max_error_lines: int = 20
    ) -> dict:
        """START HERE for "why did this build fail?". One call returns: result, agent, causes,
        parameters, commits, the failed Pipeline stage (if any) with error lines from its log,
        failed tests, and the log tail. For freestyle jobs the console log is scanned instead.
        `number` accepts aliases like 'lastBuild' or 'lastFailedBuild'."""
        client = jenkins_from(ctx)
        build_path = f"{job_path(job)}/{number}"
        build, stages, tests = await gather_limited([
            client.get_json(build_path, tree=_BUILD_TREE),
            _optional(client.get(f"{build_path}/wfapi/describe"), 404),
            _failed_tests(client, build_path),
        ])
        out: dict[str, Any] = {
            "job": job, "number": build.get("number"), "result": build.get("result"),
            "building": build.get("building"),
            "duration_s": round((build.get("duration") or 0) / 1000),
            "agent": build.get("builtOn") or "built-in", "causes": _causes(build),
            "parameters": _params(build), "commits": _commits(build),
            "failed_tests": tests,
        }
        stage_list = stages.json().get("stages", []) if stages is not None else []
        failed_stage = next((s for s in stage_list if s.get("status") in _FAILED_STATES), None)
        if stage_list:
            out["stages"] = [f"{s.get('name')}: {s.get('status')}" for s in stage_list]
        if failed_stage:
            _, text = await stage_log_text(client, build_path, failed_stage["id"])
            out["failed_stage"] = {"id": failed_stage["id"], "name": failed_stage.get("name"),
                                   "error": (failed_stage.get("error") or {}).get("message")}
        else:
            part = await log_tail(client, build_path, ANALYZE_LOG_CHARS)
            if part is not None:
                text, size = part
                out["log_scanned"] = f"last {len(text):,} chars of a {size:,}-byte log"
            else:
                text = await client.get_text(f"{build_path}/consoleText")
        lines = text.splitlines()
        out["log_lines"] = len(lines)
        out["error_lines"] = error_lines(text, max_error_lines)
        out["log_tail"] = "\n".join(lines[-15:])
        if build.get("result") == "SUCCESS":
            out["note"] = "This build succeeded; pass number='lastFailedBuild' to analyze a failure."
        return out

    @t.read
    async def compare_builds(
        ctx: Context, job: str, good: str = "lastStableBuild", bad: str = "lastBuild"
    ) -> dict:
        """"What changed?" Compare a good build with a bad one (defaults: last fully successful
        build, i.e. 'lastStableBuild', vs. latest; Jenkins counts UNSTABLE as 'successful'):
        parameter changes, agent and duration change, commits in the builds between them, and
        tests that newly fail. Use after analyze_build_failure to find the trigger of a regression."""
        client = jenkins_from(ctx)
        jp = job_path(job)
        g, b = await gather_limited([
            _optional(client.get_json(f"{jp}/{good}", tree=_BUILD_TREE), 404),
            client.get_json(f"{jp}/{bad}", tree=_BUILD_TREE),
        ])
        if g is None:
            return {"job": job, "message": f"No '{good}' build to compare with "
                    "(the job may never have succeeded)."}
        gn, bn = g["number"], b["number"]
        if gn == bn:
            return {"job": job, "message": f"'{good}' and '{bad}' are the same build (#{gn}); "
                    "pass explicit build numbers to compare, e.g. good='41', bad='42'."}
        lo, hi = min(gn, bn), max(gn, bn)
        history, g_tests, b_tests = await gather_limited([
            client.get_json(jp, tree=f"builds[number,result,changeSet[{_CHANGE_ITEMS}],"
                                     f"changeSets[{_CHANGE_ITEMS}]]{{0,100}}"),
            _failed_tests(client, f"{jp}/{gn}", limit=500),
            _failed_tests(client, f"{jp}/{bn}", limit=500),
        ])
        between = sorted((x for x in history.get("builds", []) if lo < x["number"] <= hi),
                         key=lambda x: x["number"])
        gp, bp = _params(g), _params(b)
        g_fail = {x["test"] for x in (g_tests or {}).get("failed", [])}
        b_fail = {x["test"] for x in (b_tests or {}).get("failed", [])}

        def brief(x: dict) -> dict:
            return {"number": x.get("number"), "result": x.get("result"),
                    "agent": x.get("builtOn") or "built-in",
                    "duration_s": round((x.get("duration") or 0) / 1000)}

        return {
            "job": job, "good": brief(g), "bad": brief(b),
            "parameter_changes": {k: [gp.get(k), bp.get(k)]
                                  for k in sorted(set(gp) | set(bp)) if gp.get(k) != bp.get(k)},
            "agent_changed": (g.get("builtOn") or "") != (b.get("builtOn") or ""),
            "duration_change_s": brief(b)["duration_s"] - brief(g)["duration_s"],
            "builds_between": [f"#{x['number']} {x.get('result')}" for x in between],
            "commits_between": [c for x in between for c in _commits(x, 50)][:30],
            "new_test_failures": sorted(b_fail - g_fail)[:50],
            "fixed_tests": sorted(g_fail - b_fail)[:50],
        }

    @t.read
    async def list_failing_jobs(
        ctx: Context, folder: str = "", max_depth: int = 4, include_unstable: bool = True,
        limit: int = 100,
    ) -> dict:
        """Jobs whose last build failed (and optionally is unstable or aborted), across nested
        folders, in one call. Answers "what's broken in <folder>?"."""
        items = await job_tree(jenkins_from(ctx), folder, max_depth)
        jobs = [j for j in items if j.get("color")]  # folders have no color
        wanted = {"failing"} | ({"unstable", "aborted"} if include_unstable else set())
        hits = [{"fullName": j["fullName"], "status": _status(j["color"]),
                 "building": j["color"].endswith("_anime")}
                for j in jobs if _status(j.get("color")) in wanted]
        counts = {s: sum(1 for h in hits if h["status"] == s) for s in sorted(wanted)}
        return {"folder": folder or "/", "jobs_scanned": len(jobs), "counts": counts,
                "jobs": hits[:limit], "truncated": len(hits) > limit}

    @t.read
    async def wait_for_build(
        ctx: Context, job: str = "", number: str = "", queue_id: int | None = None,
        timeout_seconds: int = 300, poll_seconds: int = 10,
    ) -> dict:
        """Wait until a build finishes and return its result. Pass `queue_id` (from
        trigger_build) to also wait for it to leave the queue, or `job` + `number` for a build
        that is already running. Times out after `timeout_seconds` (max 900) and then reports the
        current state; call again to keep waiting."""
        if queue_id is None and not (job and number):
            raise JenkinsError("Pass queue_id, or both job and number.")
        return await wait_until_done(
            ctx, queue_id=queue_id,
            build_path=f"{job_path(job)}/{number}" if queue_id is None else None,
            timeout_seconds=timeout_seconds, poll_seconds=poll_seconds,
        )
