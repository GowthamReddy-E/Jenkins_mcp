"""End-to-end tool tests: a real MCP client talks to the server in-process, Jenkins is mocked."""

import json

import httpx
import respx
from mcp import Client

from jenkins_mcp.config import Settings
from jenkins_mcp.server import create_server

J = "https://ci.test"
WRITE_TOOLS = {"trigger_build", "enable_job", "disable_job", "stop_build", "rebuild",
               "cancel_queue_item", "install_plugin", "enable_plugin", "disable_plugin"}


def server(**kw):
    return create_server(Settings(_env_file=None, url=J, username="u", api_token="t", **kw))


async def call(name: str, args: dict | None = None, **settings):
    async with Client(server(**settings)) as c:
        r = await c.call_tool(name, args or {})
    if r.is_error:
        raise AssertionError(r.content[0].text)
    sc = r.structured_content
    if sc is not None:
        return sc.get("result", sc) if set(sc) == {"result"} else sc
    return json.loads(r.content[0].text) if r.content[0].text[:1] in "[{" else r.content[0].text


async def tool_names(**settings) -> set[str]:
    async with Client(server(**settings)) as c:
        return {t.name for t in (await c.list_tools()).tools}


async def test_read_only_mode_hides_write_tools():
    full, ro = await tool_names(), await tool_names(read_only=True)
    assert WRITE_TOOLS <= full
    assert not (WRITE_TOOLS & ro)
    assert ro == full - WRITE_TOOLS


async def test_annotations():
    async with Client(server()) as c:
        tools = {t.name: t.annotations for t in (await c.list_tools()).tools}
    assert tools["get_build"].read_only_hint is True
    assert tools["stop_build"].destructive_hint is True
    assert tools["trigger_build"].read_only_hint is False


@respx.mock
async def test_errors_reach_the_model():
    respx.get(f"{J}/job/nope/api/json").mock(return_value=httpx.Response(404))
    async with Client(server()) as c:
        r = await c.call_tool("get_job", {"name": "nope"})
    assert r.is_error and "nested jobs use 'folder/job'" in r.content[0].text


@respx.mock
async def test_search_jobs_walks_folders():
    respx.get(f"{J}/api/json").mock(return_value=httpx.Response(200, json={"jobs": [
        {"name": "team", "fullName": "team", "jobs": [
            {"name": "api-build", "fullName": "team/api-build"},
            {"name": "web", "fullName": "team/web"},
        ]},
        {"name": "API-deploy", "fullName": "API-deploy"},
    ]}))
    hits = await call("search_jobs", {"query": "api"})
    assert [h["fullName"] for h in hits] == ["team/api-build", "API-deploy"]


@respx.mock
async def test_trigger_build_returns_queue_id():
    respx.post(f"{J}/job/team/job/api/buildWithParameters").mock(
        return_value=httpx.Response(201, headers={"Location": f"{J}/queue/item/42/"})
    )
    out = await call("trigger_build", {"name": "team/api", "parameters": {"ENV": "dev"}})
    assert out["queue_id"] == 42


@respx.mock
async def test_search_build_log():
    log = "\n".join(["ok"] * 5 + ["ERROR: boom"] + ["ok"] * 5)
    respx.get(f"{J}/job/a/7/consoleText").mock(return_value=httpx.Response(200, text=log))
    out = await call("search_build_log", {"job": "a", "number": "7", "pattern": "error",
                                          "context_lines": 1})
    assert out["match_count"] == 1
    assert out["matches"][0] == {"line": 6, "text": "ok\nERROR: boom\nok"}


@respx.mock
async def test_test_report_only_failures():
    respx.get(f"{J}/job/a/lastBuild/testReport/api/json").mock(return_value=httpx.Response(200, json={
        "passCount": 1, "failCount": 1, "skipCount": 0,
        "suites": [{"cases": [
            {"name": "t1", "status": "PASSED"},
            {"name": "t2", "status": "FAILED", "errorDetails": "assert 1 == 2"},
        ]}],
    }))
    out = await call("get_test_report", {"job": "a"})
    assert out["failCount"] == 1
    assert [t["name"] for t in out["failed_tests"]] == ["t2"]


@respx.mock
async def test_test_report_missing():
    respx.get(f"{J}/job/a/lastBuild/testReport/api/json").mock(return_value=httpx.Response(404))
    out = await call("get_test_report", {"job": "a"})
    assert "No test report" in out["message"]


@respx.mock
async def test_pipeline_stages():
    respx.get(f"{J}/job/p/3/wfapi/describe").mock(return_value=httpx.Response(200, json={
        "name": "#3", "status": "FAILED", "durationMillis": 10,
        "stages": [{"id": "1", "name": "Build", "status": "SUCCESS", "durationMillis": 4},
                   {"id": "2", "name": "Test", "status": "FAILED", "durationMillis": 6,
                    "error": {"message": "tests failed"}}],
    }))
    out = await call("get_pipeline_stages", {"job": "p", "number": "3"})
    assert [s["name"] for s in out["stages"]] == ["Build", "Test"]
    assert out["stages"][1]["error"]["message"] == "tests failed"


@respx.mock
async def test_rebuild_reuses_parameters():
    respx.get(f"{J}/job/a/5/api/json").mock(return_value=httpx.Response(200, json={
        "number": 5, "actions": [{}, {"parameters": [{"name": "ENV", "value": "qa"}]}],
    }))
    route = respx.post(f"{J}/job/a/buildWithParameters").mock(return_value=httpx.Response(201))
    out = await call("rebuild", {"job": "a", "number": "5"})
    assert out["parameters"] == {"ENV": "qa"}
    assert route.calls.last.request.url.params["ENV"] == "qa"


@respx.mock
async def test_server_info_includes_version():
    respx.get(f"{J}/api/json").mock(return_value=httpx.Response(
        200, json={"mode": "NORMAL"}, headers={"X-Jenkins": "2.480"}
    ))
    out = await call("get_server_info")
    assert out == {"version": "2.480", "mode": "NORMAL"}


@respx.mock
async def test_binary_artifact_not_dumped():
    respx.get(f"{J}/job/a/lastBuild/artifact/app.jar").mock(
        return_value=httpx.Response(200, content=b"PK\x00\x03binary")
    )
    out = await call("get_build_artifact", {"job": "a", "path": "app.jar"})
    assert "binary" in out


PLUGINS = {"plugins": [
    {"shortName": "git", "longName": "Git", "version": "5.2", "hasUpdate": True,
     "dependencies": [{"shortName": "scm-api", "version": "1.0", "optional": False}]},
    {"shortName": "scm-api", "longName": "SCM API", "version": "1.0", "hasUpdate": False,
     "dependencies": []},
]}


@respx.mock
async def test_list_plugins_filters():
    respx.get(f"{J}/pluginManager/api/json").mock(return_value=httpx.Response(200, json=PLUGINS))
    assert [p["shortName"] for p in await call("list_plugins", {"only_updates": True})] == ["git"]
    assert [p["shortName"] for p in await call("list_plugins", {"query": "scm"})] == ["scm-api"]


@respx.mock
async def test_get_plugin_with_dependents():
    respx.get(f"{J}/pluginManager/api/json").mock(return_value=httpx.Response(200, json=PLUGINS))
    out = await call("get_plugin", {"name": "scm-api"})
    assert out["version"] == "1.0" and out["dependents"] == ["git"]


@respx.mock
async def test_get_plugin_not_installed():
    respx.get(f"{J}/pluginManager/api/json").mock(return_value=httpx.Response(200, json=PLUGINS))
    async with Client(server()) as c:
        r = await c.call_tool("get_plugin", {"name": "nope"})
    assert r.is_error and "not installed" in r.content[0].text


@respx.mock
async def test_install_plugin_posts_xml():
    route = respx.post(f"{J}/pluginManager/installNecessaryPlugins").mock(
        return_value=httpx.Response(200)
    )
    await call("install_plugin", {"name": "git", "version": "5.2.1"})
    req = route.calls.last.request
    assert req.headers["content-type"] == "text/xml"
    assert req.content == b'<jenkins><install plugin="git@5.2.1" /></jenkins>'


async def test_install_plugin_rejects_bad_name():
    async with Client(server()) as c:
        r = await c.call_tool("install_plugin", {"name": 'git" /><install plugin="evil'})
    assert r.is_error and "Invalid plugin id" in r.content[0].text


@respx.mock
async def test_plugin_install_status():
    respx.get(f"{J}/updateCenter/api/json").mock(return_value=httpx.Response(200, json={
        "restartRequiredForCompletion": True,
        "jobs": [
            {"_class": "hudson.model.UpdateCenter$ConnectionCheckJob", "id": 1},
            {"_class": "hudson.model.UpdateCenter$InstallationJob", "id": 2, "name": "git",
             "status": {"type": "Success"}},
        ],
    }))
    out = await call("get_plugin_install_status")
    assert out["restartRequiredForCompletion"] is True
    assert out["jobs"] == [{"id": 2, "plugin": "git", "type": "InstallationJob",
                            "status": "Success", "error": None}]


@respx.mock
async def test_disable_plugin():
    route = respx.post(f"{J}/pluginManager/plugin/git/makeDisabled").mock(
        return_value=httpx.Response(200)
    )
    assert "disabled" in await call("disable_plugin", {"name": "git"})
    assert route.called
