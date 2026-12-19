"""Tests for compact output, caching, parallel fetches, insight tools, waiting, prompts, presets."""

import httpx
import pytest
import respx
from mcp import Client

from jenkins_mcp.config import Settings
from jenkins_mcp.tools import _common
from jenkins_mcp.tools._common import compact
from tests.test_tools import J, call, server, tool_names

FAIL_LOG = "\n".join(
    ["Started by user alice", "Checking out repo"]
    + ["ok"] * 30
    + ["remote: Invalid username or password", "fatal: Authentication failed for repo",
       "ERROR: Error fetching remote repo 'origin'", "Finished: FAILURE"]
)


# ---- compact output ---------------------------------------------------------------------------

def test_compact_rules():
    data = {
        "_class": "org.jenkinsci.plugins.workflow.job.WorkflowJob",
        "fullName": "team/api", "name": "api", "url": f"{J}/job/team/job/api/",
        "description": None, "note": "", "actions": [{}, {"_class": "x.CauseAction", "a": 1}, {}],
        "lastBuild": {"number": 3, "url": f"{J}/job/team/job/api/3/"},
    }
    assert compact(data, J) == {
        "type": "WorkflowJob", "fullName": "team/api",
        "actions": [{"type": "CauseAction", "a": 1}],
        "lastBuild": {"number": 3, "url": "job/team/job/api/3/"},
    }


def test_compact_keeps_existing_type_and_falsy_values():
    assert compact({"_class": "a.B", "type": "String", "n": 0, "ok": False, "xs": []}) == {
        "type": "String", "n": 0, "ok": False, "xs": []}


@respx.mock
async def test_tool_output_is_compacted():
    respx.get(f"{J}/api/json").mock(return_value=httpx.Response(200, json={"jobs": [
        {"_class": "hudson.model.FreeStyleProject", "name": "a", "fullName": "a",
         "url": f"{J}/job/a/", "color": "blue"}]}))
    assert await call("list_jobs") == [{"type": "FreeStyleProject", "fullName": "a", "color": "blue"}]


# ---- caching ----------------------------------------------------------------------------------

@respx.mock
async def test_job_tree_cached_and_cleared_by_post():
    tree = respx.get(f"{J}/api/json").mock(return_value=httpx.Response(200, json={"jobs": [
        {"name": "a", "fullName": "a", "color": "red"}]}))
    respx.post(f"{J}/job/a/build").mock(return_value=httpx.Response(201))
    async with Client(server()) as c:
        await c.call_tool("search_jobs", {"query": "a"})
        await c.call_tool("list_failing_jobs", {})        # same tree -> served from cache
        assert tree.call_count == 1
        await c.call_tool("trigger_build", {"name": "a"})  # any POST clears the cache
        await c.call_tool("search_jobs", {"query": "a"})
        assert tree.call_count == 2


@respx.mock
async def test_plugin_requests_cached():
    route = respx.get(f"{J}/pluginManager/api/json").mock(return_value=httpx.Response(
        200, json={"plugins": [{"shortName": "git", "version": "5", "dependencies": []}]}))
    async with Client(server()) as c:
        await c.call_tool("list_plugins", {})
        await c.call_tool("list_plugins", {"only_updates": True})  # cached
        await c.call_tool("get_plugin", {"name": "git"})            # detail tree: 1 request
        await c.call_tool("get_plugin", {"name": "git"})            # cached
    trees = [c.request.url.params["tree"] for c in route.calls]
    assert len(trees) == 2 and "dependencies" not in trees[0] and "dependencies" in trees[1]


# ---- parallel stage logs ----------------------------------------------------------------------

@respx.mock
async def test_stage_log_fetches_steps_in_parallel_keeps_order():
    respx.get(f"{J}/job/p/1/execution/node/5/wfapi/describe").mock(return_value=httpx.Response(
        200, json={"name": "Build", "status": "FAILED", "stageFlowNodes": [
            {"id": str(i), "name": f"step{i}", "status": "SUCCESS"} for i in range(6, 12)]}))
    for i in range(6, 12):
        respx.get(f"{J}/job/p/1/execution/node/{i}/wfapi/log").mock(
            return_value=httpx.Response(200, json={"text": f"log {i}"}))
    out = await call("get_stage_log", {"job": "p", "number": "1", "stage_id": "5"})
    assert [line for line in out.splitlines() if line.startswith("log")] == [
        f"log {i}" for i in range(6, 12)]


# ---- analyze_build_failure ---------------------------------------------------------------------

def _build_json(number=7, result="FAILURE", agent="agent-1", params=None, commits=()):
    return {"number": number, "result": result, "building": False, "duration": 34000,
            "builtOn": agent,
            "actions": [{}, {"causes": [{"shortDescription": "Started by user alice"}]},
                        {"parameters": [{"name": k, "value": v} for k, v in (params or {}).items()]}],
            "changeSets": [{"items": [{"commitId": c, "msg": f"msg {c}",
                                       "author": {"fullName": "bob"}} for c in commits]}]}


@respx.mock
async def test_analyze_freestyle_failure_uses_console_log():
    respx.get(f"{J}/job/a/lastBuild/api/json").mock(
        return_value=httpx.Response(200, json=_build_json(params={"ENV": "qa"}, commits=["abc123"])))
    respx.get(f"{J}/job/a/lastBuild/wfapi/describe").mock(return_value=httpx.Response(404))
    respx.get(f"{J}/job/a/lastBuild/testReport/api/json").mock(return_value=httpx.Response(404))
    respx.head(f"{J}/job/a/lastBuild/logText/progressiveText").mock(
        return_value=httpx.Response(200, headers={"X-Text-Size": str(len(FAIL_LOG))}))  # small log
    respx.get(f"{J}/job/a/lastBuild/consoleText").mock(return_value=httpx.Response(200, text=FAIL_LOG))
    out = await call("analyze_build_failure", {"job": "a"})
    assert out["result"] == "FAILURE" and out["agent"] == "agent-1" and out["duration_s"] == 34
    assert out["parameters"] == {"ENV": "qa"} and out["causes"] == ["Started by user alice"]
    assert out["commits"] == [{"commit": "abc123", "author": "bob", "msg": "msg abc123"}]
    assert "failed_tests" not in out and "stages" not in out  # 404s handled, Nones compacted away
    texts = [e["text"] for e in out["error_lines"]]
    assert "fatal: Authentication failed for repo" in texts
    assert "ok" not in texts and out["log_tail"].endswith("Finished: FAILURE")


@respx.mock
async def test_analyze_pipeline_failure_reads_failed_stage_and_tests():
    respx.get(f"{J}/job/p/9/api/json").mock(return_value=httpx.Response(200, json=_build_json(9)))
    respx.get(f"{J}/job/p/9/wfapi/describe").mock(return_value=httpx.Response(200, json={"stages": [
        {"id": "3", "name": "Build", "status": "SUCCESS"},
        {"id": "8", "name": "Test", "status": "FAILED", "error": {"message": "script returned 1"}}]}))
    respx.get(f"{J}/job/p/9/testReport/api/json").mock(return_value=httpx.Response(200, json={
        "failCount": 1, "passCount": 9, "skipCount": 0, "suites": [{"cases": [
            {"className": "a.B", "name": "t1", "status": "FAILED", "errorDetails": "1 != 2"},
            {"className": "a.B", "name": "t2", "status": "PASSED"}]}]}))
    respx.get(f"{J}/job/p/9/execution/node/8/wfapi/describe").mock(return_value=httpx.Response(
        200, json={"name": "Test", "status": "FAILED",
                   "stageFlowNodes": [{"id": "9", "name": "sh", "status": "FAILED"}]}))
    respx.get(f"{J}/job/p/9/execution/node/9/wfapi/log").mock(
        return_value=httpx.Response(200, json={"text": "running\nAssertionError: 1 != 2\n"}))
    console = respx.get(f"{J}/job/p/9/consoleText")
    out = await call("analyze_build_failure", {"job": "p", "number": "9"})
    assert out["failed_stage"] == {"id": "8", "name": "Test", "error": "script returned 1"}
    assert out["stages"] == ["Build: SUCCESS", "Test: FAILED"]
    assert out["failed_tests"]["failed"] == [{"test": "a.B.t1", "error": "1 != 2"}]
    assert [e["text"] for e in out["error_lines"]] == ["AssertionError: 1 != 2"]
    assert not console.called  # only the failed stage's log was read


# ---- compare_builds ------------------------------------------------------------------------

@respx.mock
async def test_compare_builds():
    respx.get(f"{J}/job/a/lastStableBuild/api/json").mock(return_value=httpx.Response(
        200, json=_build_json(5, "SUCCESS", "agent-1", {"ENV": "qa", "V": "1"})))
    respx.get(f"{J}/job/a/lastBuild/api/json").mock(return_value=httpx.Response(
        200, json=_build_json(8, "FAILURE", "agent-2", {"ENV": "prod", "V": "1"})))
    respx.get(f"{J}/job/a/api/json").mock(return_value=httpx.Response(200, json={"builds": [
        {"number": n, "result": r, "changeSets": [{"items": [
            {"commitId": f"c{n}", "msg": f"change {n}", "author": {"fullName": "bob"}}]}]}
        for n, r in ((9, "FAILURE"), (8, "FAILURE"), (7, "FAILURE"), (6, "SUCCESS"), (5, "SUCCESS"))]}))
    respx.get(f"{J}/job/a/5/testReport/api/json").mock(return_value=httpx.Response(200, json={
        "suites": [{"cases": [{"className": "T", "name": "old", "status": "FAILED"}]}]}))
    respx.get(f"{J}/job/a/8/testReport/api/json").mock(return_value=httpx.Response(200, json={
        "suites": [{"cases": [{"className": "T", "name": "new", "status": "REGRESSION"}]}]}))
    out = await call("compare_builds", {"job": "a"})
    assert out["parameter_changes"] == {"ENV": ["qa", "prod"]}
    assert out["agent_changed"] is True
    assert out["builds_between"] == ["#6 SUCCESS", "#7 FAILURE", "#8 FAILURE"]
    assert [c["commit"] for c in out["commits_between"]] == ["c6", "c7", "c8"]
    assert out["new_test_failures"] == ["T.new"] and out["fixed_tests"] == ["T.old"]


@respx.mock
async def test_compare_builds_without_success():
    respx.get(f"{J}/job/a/lastStableBuild/api/json").mock(return_value=httpx.Response(404))
    respx.get(f"{J}/job/a/lastBuild/api/json").mock(return_value=httpx.Response(200, json=_build_json()))
    out = await call("compare_builds", {"job": "a"})
    assert "never have succeeded" in out["message"]


# ---- list_failing_jobs -------------------------------------------------------------------------

@respx.mock
async def test_list_failing_jobs():
    respx.get(f"{J}/job/team/api/json").mock(return_value=httpx.Response(200, json={"jobs": [
        {"fullName": "team/a", "color": "red"},
        {"fullName": "team/b", "color": "yellow_anime"},
        {"fullName": "team/c", "color": "blue"},
        {"fullName": "team/sub", "jobs": [{"fullName": "team/sub/d", "color": "red_anime"}]},
    ]}))
    out = await call("list_failing_jobs", {"folder": "team"})
    assert out["jobs_scanned"] == 4 and out["counts"]["failing"] == 2
    assert [(j["fullName"], j["status"], j["building"]) for j in out["jobs"]] == [
        ("team/a", "failing", False), ("team/b", "unstable", True), ("team/sub/d", "failing", True)]
    only_failing = await call("list_failing_jobs", {"folder": "team", "include_unstable": False})
    assert [j["fullName"] for j in only_failing["jobs"]] == ["team/a", "team/sub/d"]


# ---- waiting ----------------------------------------------------------------------------------

@pytest.fixture
def fast_poll(monkeypatch):
    monkeypatch.setattr(_common, "MIN_POLL_SECONDS", 0.0)
    monkeypatch.setattr(_common, "DEFAULT_POLL_SECONDS", 0.0)


@respx.mock
async def test_trigger_build_and_wait(fast_poll):
    respx.post(f"{J}/job/a/build").mock(
        return_value=httpx.Response(201, headers={"Location": f"{J}/queue/item/42/"}))
    respx.get(f"{J}/queue/item/42/api/json").mock(side_effect=[
        httpx.Response(200, json={"why": "Waiting for next available executor"}),
        httpx.Response(200, json={"executable": {"number": 12, "url": f"{J}/job/a/12/"}}),
    ])
    respx.get(f"{J}/job/a/12/api/json").mock(side_effect=[
        httpx.Response(200, json={"number": 12, "building": True}),
        httpx.Response(200, json={"number": 12, "building": False, "result": "SUCCESS",
                                  "duration": 5000, "url": f"{J}/job/a/12/"}),
    ])
    out = await call("trigger_build", {"name": "a", "wait": True})
    assert out["queue_id"] == 42
    assert out["outcome"]["state"] == "finished" and out["outcome"]["result"] == "SUCCESS"
    assert out["outcome"]["number"] == 12 and out["outcome"]["url"] == "job/a/12/"


@respx.mock
async def test_wait_for_build_times_out(fast_poll):
    respx.get(f"{J}/job/a/3/api/json").mock(
        return_value=httpx.Response(200, json={"number": 3, "building": True}))
    out = await call("wait_for_build", {"job": "a", "number": "3", "timeout_seconds": 0})
    assert out["state"] == "building" and out["timed_out"] is True


async def test_wait_for_build_needs_target():
    async with Client(server()) as c:
        r = await c.call_tool("wait_for_build", {})
    assert r.is_error and "queue_id" in r.content[0].text


# ---- prompts and presets ----------------------------------------------------------------------

async def test_prompts():
    async with Client(server()) as c:
        names = {p.name for p in (await c.list_prompts()).prompts}
        assert names == {"investigate_failure", "folder_health", "jenkins_health"}
        r = await c.get_prompt("investigate_failure", {"job": "team/api"})
    text = r.messages[0].content.text
    assert "analyze_build_failure(job='team/api', number='lastBuild')" in text


async def test_prompts_hidden_without_insights():
    async with Client(server(toolsets="jobs")) as c:
        assert (await c.list_prompts()).prompts == []


async def test_presets():
    triage = await tool_names(toolsets="triage", read_only=True)
    assert {"analyze_build_failure", "compare_builds", "search_jobs", "get_stage_log"} <= triage
    assert "list_plugins" not in triage and "trigger_build" not in triage
    assert {"list_nodes", "list_plugins"} <= await tool_names(toolsets="ops")
    assert await tool_names(toolsets="all") == await tool_names()


def test_unknown_toolset_lists_presets():
    with pytest.raises(ValueError, match="presets: triage, ops, all"):
        Settings(_env_file=None, url="https://x", toolsets="nope")


# ---- big logs: only the end is downloaded ---------------------------------------------------

NOTE = "\x1b[8mha:////4Ab+/x=\x1b[0m"


def _raw_tail(lines: int) -> str:
    """What progressiveText returns: CRLF line ends, hidden notes, a partial first line."""
    body = "\r\n".join(f"{NOTE}[Pipeline] step {i}" for i in range(lines))
    return "artial line from the cut\r\n" + body + "\r\nERROR: boom\r\nFinished: FAILURE\r\n"


@respx.mock
async def test_get_build_log_tail_downloads_only_the_end():
    head = respx.head(f"{J}/job/a/9/logText/progressiveText").mock(
        return_value=httpx.Response(200, headers={"X-Text-Size": "50000000"}))
    part = respx.get(f"{J}/job/a/9/logText/progressiveText").mock(
        return_value=httpx.Response(200, text=_raw_tail(50)))
    full = respx.get(f"{J}/job/a/9/consoleText")
    out = await call("get_build_log", {"job": "a", "number": "9", "max_chars": 500})
    assert head.called and not full.called
    assert int(part.calls.last.request.url.params["start"]) > 49_000_000
    assert out.startswith("...[log is 50,000,000 bytes; showing the end]...")
    assert out.endswith("ERROR: boom\nFinished: FAILURE\n")
    assert "\x1b" not in out and "\r" not in out and "artial line" not in out


@respx.mock
async def test_get_build_log_falls_back_without_progressive_text():
    respx.head(f"{J}/job/a/9/logText/progressiveText").mock(return_value=httpx.Response(404))
    respx.get(f"{J}/job/a/9/consoleText").mock(return_value=httpx.Response(200, text="all\nof it\n"))
    assert await call("get_build_log", {"job": "a", "number": "9"}) == "all\nof it\n"


@respx.mock
async def test_analyze_big_freestyle_log_scans_only_the_end():
    respx.get(f"{J}/job/a/lastBuild/api/json").mock(return_value=httpx.Response(200, json=_build_json()))
    respx.get(f"{J}/job/a/lastBuild/wfapi/describe").mock(return_value=httpx.Response(404))
    respx.get(f"{J}/job/a/lastBuild/testReport/api/json").mock(return_value=httpx.Response(404))
    respx.head(f"{J}/job/a/lastBuild/logText/progressiveText").mock(
        return_value=httpx.Response(200, headers={"X-Text-Size": "35000000"}))
    respx.get(f"{J}/job/a/lastBuild/logText/progressiveText").mock(
        return_value=httpx.Response(200, text=_raw_tail(20)))
    full = respx.get(f"{J}/job/a/lastBuild/consoleText")
    out = await call("analyze_build_failure", {"job": "a"})
    assert not full.called and "35,000,000-byte log" in out["log_scanned"]
    assert [e["text"] for e in out["error_lines"]] == ["ERROR: boom"]


@respx.mock
async def test_compare_builds_same_build_is_reported():
    respx.get(f"{J}/job/a/lastStableBuild/api/json").mock(
        return_value=httpx.Response(200, json=_build_json(19, "SUCCESS")))
    respx.get(f"{J}/job/a/lastBuild/api/json").mock(
        return_value=httpx.Response(200, json=_build_json(19, "SUCCESS")))
    out = await call("compare_builds", {"job": "a"})
    assert "same build (#19)" in out["message"]
