"""Opt-in 'access' toolset: CloudBees RBAC group membership (Jenkins mocked)."""

import json

import httpx
import respx
from mcp import Client

from tests.test_tools import J, call, server, tool_names

ACCESS = {"list_groups", "get_group", "add_group_member", "remove_group_member"}


def _groups(*members_by_group):
    return {"groups": [{"name": name, "roles": ["builder"], "members": list(m), "users": list(m),
                        "groups": [], "roleAssignments": [{"role": "builder", "offset": 0}]}
                       for name, m in members_by_group]}


async def test_access_is_opt_in():
    assert not ACCESS & await tool_names()                       # default: not loaded
    assert not ACCESS & await tool_names(toolsets="all")         # "all" excludes opt-in groups
    assert ACCESS <= await tool_names(toolsets="triage,access")
    assert await tool_names(toolsets="access", read_only=True) == {"list_groups", "get_group"}


@respx.mock
async def test_list_groups_root_and_folder():
    respx.get(f"{J}/groups/api/json").mock(return_value=httpx.Response(200, json=_groups(("Builders", ["a", "b"]))))
    respx.get(f"{J}/job/team/groups/api/json").mock(return_value=httpx.Response(200, json=_groups(("T", ["c"]))))
    assert (await call("list_groups", toolsets="access"))[0] == {
        "name": "Builders", "roles": ["builder"], "members": ["a", "b"], "member_count": 2}
    assert (await call("list_groups", {"folder": "team"}, toolsets="access"))[0]["name"] == "T"


@respx.mock
async def test_add_member_posts_and_verifies(_isolated_audit_log):
    respx.get(f"{J}/job/team/groups/api/json").mock(side_effect=[
        httpx.Response(200, json=_groups(("Builders", ["a"]))),
        httpx.Response(200, json=_groups(("Builders", ["a", "jdoe"]))),
    ])
    add = respx.post(f"{J}/job/team/groups/Builders/addMember").mock(return_value=httpx.Response(200))
    out = await call("add_group_member", {"group": "Builders", "member": "jdoe", "folder": "team"},
                     toolsets="access")
    assert add.calls.last.request.url.params["name"] == "jdoe"
    assert out == {"group": "Builders", "folder": "team", "member": "jdoe", "changed": True,
                   "roles_granted": ["builder"], "member_count": 2}
    [entry] = [json.loads(line) for line in _isolated_audit_log.read_text().splitlines()]
    assert entry["tool"] == "add_group_member" and entry["args"]["member"] == "jdoe"


@respx.mock
async def test_add_existing_member_changes_nothing():
    respx.get(f"{J}/groups/api/json").mock(return_value=httpx.Response(200, json=_groups(("Builders", ["jdoe"]))))
    add = respx.post(f"{J}/groups/Builders/addMember")
    out = await call("add_group_member", {"group": "Builders", "member": "jdoe"}, toolsets="access")
    assert out["changed"] is False and not add.called


@respx.mock
async def test_add_to_unknown_group_lists_real_names():
    respx.get(f"{J}/groups/api/json").mock(return_value=httpx.Response(200, json=_groups(("Builders", []))))
    async with Client(server(toolsets="access")) as c:
        r = await c.call_tool("add_group_member", {"group": "builders", "member": "jdoe"})
    assert r.is_error and "Groups there: Builders" in r.content[0].text


@respx.mock
async def test_add_reports_when_jenkins_did_not_apply_it():
    respx.get(f"{J}/groups/api/json").mock(return_value=httpx.Response(200, json=_groups(("Builders", []))))
    respx.post(f"{J}/groups/Builders/addMember").mock(return_value=httpx.Response(200))
    async with Client(server(toolsets="access")) as c:
        r = await c.call_tool("add_group_member", {"group": "Builders", "member": "ghost"})
    assert r.is_error and "is not listed" in r.content[0].text


@respx.mock
async def test_remove_member_and_directory_group_names():
    dn = "CN=team,OU=Groups,DC=example,DC=com"
    respx.get(f"{J}/groups/api/json").mock(side_effect=[
        httpx.Response(200, json=_groups(("Builders", ["a", dn]))),
        httpx.Response(200, json=_groups(("Builders", ["a"]))),
    ])
    rm = respx.post(f"{J}/groups/Builders/removeMember").mock(return_value=httpx.Response(200))
    out = await call("remove_group_member", {"group": "Builders", "member": dn}, toolsets="access")
    assert rm.calls.last.request.url.params["name"] == dn and out["changed"] is True


@respx.mock
async def test_remove_non_member_changes_nothing():
    respx.get(f"{J}/groups/api/json").mock(return_value=httpx.Response(200, json=_groups(("Builders", ["a"]))))
    rm = respx.post(f"{J}/groups/Builders/removeMember")
    out = await call("remove_group_member", {"group": "Builders", "member": "zzz"}, toolsets="access")
    assert out["changed"] is False and not rm.called


async def test_invalid_member_rejected():
    async with Client(server(toolsets="access")) as c:
        r = await c.call_tool("add_group_member", {"group": "Builders", "member": "bad\nname"})
    assert r.is_error and "Invalid member" in r.content[0].text


@respx.mock
async def test_no_rbac_plugin_gives_clear_error():
    respx.get(f"{J}/groups/api/json").mock(return_value=httpx.Response(404))
    async with Client(server(toolsets="access")) as c:
        r = await c.call_tool("list_groups", {})
    assert r.is_error and "nectar-rbac" in r.content[0].text
