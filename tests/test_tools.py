"""End-to-end tool tests: a real MCP client talks to the server in-process, Jenkins is mocked."""

import json

import httpx
import respx
from mcp import Client

from jenkins_mcp.config import Settings
from jenkins_mcp.server import create_server

J = "https://ci.test"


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


async def test_read_only_mode_keeps_exactly_the_read_only_tools():
    async with Client(server()) as c:
        tools = (await c.list_tools()).tools
    read_tools = {t.name for t in tools if t.annotations.read_only_hint}
    assert {"stop_build", "delete_job", "submit_input", "safe_restart"}.isdisjoint(read_tools)
    assert await tool_names(read_only=True) == read_tools


async def test_every_tool_is_annotated():
    async with Client(server()) as c:
        for t in (await c.list_tools()).tools:
            assert t.annotations is not None and t.annotations.read_only_hint is not None, t.name


async def test_toolsets_filter():
    names = await tool_names(toolsets="plugins, credentials")
    assert names == {"list_plugins", "get_plugin", "get_plugin_install_status", "install_plugin",
                     "enable_plugin", "disable_plugin", "list_credentials"}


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
    assert await call("list_plugins", {"only_updates": True}) == [
        {"name": "git", "version": "5.2", "flags": ["update-available"]}]
    assert await call("list_plugins", {"query": "scm"}) == [{"name": "scm-api", "version": "1.0"}]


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
    route = respx.get(f"{J}/updateCenter/api/json").mock(return_value=httpx.Response(200, json={
        "restartRequiredForCompletion": True,
        "jobs": [
            {"_class": "hudson.model.UpdateCenter$ConnectionCheckJob", "id": 1},
            {"_class": "hudson.model.UpdateCenter$InstallationJob", "id": 2, "name": "git",
             "status": {"type": "Success"}},
        ],
    }))
    out = await call("get_plugin_install_status")
    assert out["restartRequiredForCompletion"] is True
    assert out["jobs"] == [{"id": 2, "plugin": "git", "type": "InstallationJob", "status": "Success"}]
    assert "depth" not in route.calls.last.request.url.params  # tree= instead of the slow depth=1


@respx.mock
async def test_disable_plugin():
    route = respx.post(f"{J}/pluginManager/plugin/git/makeDisabled").mock(
        return_value=httpx.Response(200)
    )
    assert "disabled" in await call("disable_plugin", {"name": "git"})
    assert route.called


# ---- pipeline -------------------------------------------------------------------------------

@respx.mock
async def test_pending_inputs():
    respx.get(f"{J}/job/p/9/wfapi/pendingInputActions").mock(return_value=httpx.Response(200, json=[
        {"id": "Deploy", "message": "Deploy to prod?", "proceedText": "Yes",
         "inputs": [{"name": "VERSION", "type": "StringParameterDefinition",
                     "definition": {"defaultVal": "1.0"}}]},
    ]))
    out = await call("get_pending_inputs", {"job": "p", "number": "9"})
    assert out[0]["id"] == "Deploy"
    assert out[0]["parameters"][0] == {"name": "VERSION", "type": "StringParameterDefinition",
                                       "default": "1.0"}


@respx.mock
async def test_submit_input_approve_with_params_and_abort():
    submit = respx.post(f"{J}/job/p/9/input/Deploy/submit").mock(return_value=httpx.Response(200))
    abort = respx.post(f"{J}/job/p/9/input/Deploy/abort").mock(return_value=httpx.Response(200))
    await call("submit_input", {"job": "p", "number": 9, "input_id": "Deploy", "approve": True,
                                "parameters": {"VERSION": "2.0"}})
    form = submit.calls.last.request.content.decode()
    assert "proceed=Proceed" in form and "VERSION" in form
    await call("submit_input", {"job": "p", "number": 9, "input_id": "Deploy", "approve": False})
    assert abort.called


@respx.mock
async def test_submit_input_without_params_uses_proceed_empty():
    route = respx.post(f"{J}/job/p/9/input/Ok/proceedEmpty").mock(return_value=httpx.Response(200))
    await call("submit_input", {"job": "p", "number": 9, "input_id": "Ok", "approve": True})
    assert route.called


@respx.mock
async def test_stage_log_strips_html():
    respx.get(f"{J}/job/p/9/execution/node/12/wfapi/describe").mock(return_value=httpx.Response(
        200, json={"name": "Test", "status": "FAILED",
                   "stageFlowNodes": [{"id": "13", "name": "Shell Script", "status": "FAILED",
                                       "parameterDescription": "make test"}]}))
    respx.get(f"{J}/job/p/9/execution/node/13/wfapi/log").mock(return_value=httpx.Response(
        200, json={"text": "<span>FAIL: a &lt; b</span>\n"}))
    out = await call("get_stage_log", {"job": "p", "number": "9", "stage_id": "12"})
    assert out == "Stage: Test [FAILED]\n--- make test [FAILED]\nFAIL: a < b"


@respx.mock
async def test_scan_multibranch():
    route = respx.post(f"{J}/job/org/job/repo/build").mock(return_value=httpx.Response(200))
    await call("scan_multibranch", {"name": "org/repo"})
    assert route.calls.last.request.url.params["delay"] == "0"


# ---- job management -------------------------------------------------------------------------

@respx.mock
async def test_create_job_in_folder_posts_xml():
    route = respx.post(f"{J}/job/team/createItem").mock(return_value=httpx.Response(200))
    await call("create_job", {"name": "new", "folder": "team", "config_xml": "<project/>"})
    req = route.calls.last.request
    assert req.url.params["name"] == "new" and req.content == b"<project/>"
    assert req.headers["content-type"] == "application/xml"


@respx.mock
async def test_copy_job_uses_absolute_source():
    route = respx.post(f"{J}/createItem").mock(return_value=httpx.Response(200))
    await call("copy_job", {"source": "team/api", "new_name": "api-copy"})
    p = route.calls.last.request.url.params
    assert (p["mode"], p["from"], p["name"]) == ("copy", "/team/api", "api-copy")


async def test_new_job_name_with_slash_rejected():
    async with Client(server()) as c:
        r = await c.call_tool("create_job", {"name": "a/b", "config_xml": "<project/>"})
    assert r.is_error and "Invalid job name" in r.content[0].text


@respx.mock
async def test_rename_and_delete_job():
    rename = respx.post(f"{J}/job/a/confirmRename").mock(return_value=httpx.Response(200))
    delete = respx.post(f"{J}/job/a/doDelete").mock(return_value=httpx.Response(200))
    await call("rename_job", {"name": "a", "new_name": "b"})
    assert rename.calls.last.request.url.params["newName"] == "b"
    await call("delete_job", {"name": "a"})
    assert delete.called


# ---- nodes / system / views / credentials ---------------------------------------------------

@respx.mock
async def test_take_node_offline_only_when_online():
    state = respx.get(f"{J}/computer/agent-1/api/json")
    toggle = respx.post(f"{J}/computer/agent-1/toggleOffline").mock(return_value=httpx.Response(200))
    state.mock(return_value=httpx.Response(200, json={"temporarilyOffline": False}))
    assert "now offline" in await call("take_node_offline", {"name": "agent-1", "reason": "maint"})
    assert toggle.calls.last.request.url.params["offlineMessage"] == "maint"
    state.mock(return_value=httpx.Response(200, json={"temporarilyOffline": True}))
    assert "already offline" in await call("take_node_offline", {"name": "agent-1"})
    assert toggle.call_count == 1


@respx.mock
async def test_quiet_down_and_safe_restart():
    q = respx.post(f"{J}/quietDown").mock(return_value=httpx.Response(200))
    r = respx.post(f"{J}/safeRestart").mock(return_value=httpx.Response(200))
    await call("quiet_down", {"reason": "upgrade"})
    assert q.calls.last.request.url.params["reason"] == "upgrade"
    await call("safe_restart")
    assert r.called


@respx.mock
async def test_view_management():
    create = respx.post(f"{J}/createView").mock(return_value=httpx.Response(200))
    add = respx.post(f"{J}/view/My%20View/addJobToView").mock(return_value=httpx.Response(200))
    await call("create_view", {"name": "My View"})
    assert "mode=hudson.model.ListView" in create.calls.last.request.content.decode()
    await call("add_job_to_view", {"view": "My View", "job": "team/api"})
    assert add.calls.last.request.url.params["name"] == "team/api"


@respx.mock
async def test_list_credentials_global_and_folder():
    g = respx.get(f"{J}/credentials/store/system/domain/_/api/json").mock(
        return_value=httpx.Response(200, json={"credentials": [{"id": "github-token"}]}))
    f = respx.get(f"{J}/job/team/credentials/store/folder/domain/_/api/json").mock(
        return_value=httpx.Response(200, json={"credentials": [{"id": "team-key"}]}))
    assert (await call("list_credentials"))[0]["id"] == "github-token"
    assert (await call("list_credentials", {"folder": "team"}))[0]["id"] == "team-key"
    assert g.called and f.called


@respx.mock
async def test_get_job_falls_back_when_fields_blocked():
    """CloudBees CI style: some job fields are rejected with HTTP 400."""
    blocked = ("/job/a/api/json request with fields [color, firstBuild, healthReport, inQueue, "
               "lastBuild, queueItem] is not supported")

    def job_api(request):
        tree = request.url.params["tree"]
        if any(f in tree for f in ("color", "healthReport", "inQueue", "lastBuild[")):
            return httpx.Response(400, text=blocked)
        return httpx.Response(200, json={"name": "a", "lastCompletedBuild": {"number": 6}})

    respx.get(f"{J}/job/a/api/json").mock(side_effect=job_api)
    respx.get(f"{J}/job/a/lastBuild/api/json").mock(
        return_value=httpx.Response(200, json={"number": 7, "url": f"{J}/job/a/7/"})
    )
    out = await call("get_job", {"name": "a"})
    assert out["name"] == "a" and out["lastBuild"]["number"] == 7
    assert out["unavailable_fields"] == ["color", "healthReport", "inQueue"]


@respx.mock
async def test_get_job_other_400_still_raises():
    respx.get(f"{J}/job/a/api/json").mock(return_value=httpx.Response(400, text="bad"))
    async with Client(server()) as c:
        r = await c.call_tool("get_job", {"name": "a"})
    assert r.is_error and "400" in r.content[0].text
