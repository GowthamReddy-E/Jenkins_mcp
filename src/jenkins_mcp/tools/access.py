"""Access tools (opt-in toolset "access"): CloudBees RBAC groups defined in Jenkins.

Only membership of existing groups can change; groups and roles are never created, deleted or
re-assigned. Directory groups (LDAP / Active Directory) are managed outside Jenkins and can't be
changed here; they can only be *added as members* of a Jenkins RBAC group.
Needs the CloudBees RBAC plugin (nectar-rbac) and permission to manage groups.
"""

from urllib.parse import quote

from mcp.server.mcpserver import Context

from jenkins_mcp.client import JenkinsClient, JenkinsError, job_path
from jenkins_mcp.tools._common import Registrar, jenkins_from

MAX_MEMBER_CHARS = 256


def _groups_path(folder: str) -> str:
    return f"{job_path(folder)}/groups" if folder else "/groups"


async def _groups(client: JenkinsClient, folder: str) -> list[dict]:
    try:
        data = await client.get_json(
            _groups_path(folder),
            tree="groups[name,description,members,users,groups,roles,roleAssignments[*]]",
        )
    except JenkinsError as e:
        if e.status == 404:
            raise JenkinsError(
                f"No RBAC groups endpoint at '{folder or '/'}': the CloudBees RBAC plugin "
                "(nectar-rbac) may not be installed, or the folder doesn't exist.", status=404,
            ) from e
        raise
    return data.get("groups", [])


async def _group(client: JenkinsClient, folder: str, name: str) -> dict:
    groups = await _groups(client, folder)
    match = next((g for g in groups if g.get("name") == name), None)
    if match is None:
        known = ", ".join(sorted(g.get("name", "?") for g in groups)) or "none"
        raise JenkinsError(f"No RBAC group '{name}' in '{folder or '/'}'. Groups there: {known}. "
                           "Names are case-sensitive; this tool doesn't create groups.")
    return match


def _check_member(member: str) -> str:
    member = member.strip()
    if not member or len(member) > MAX_MEMBER_CHARS or any(ord(ch) < 32 for ch in member):
        raise JenkinsError("Invalid member: give a Jenkins user ID (e.g. 'jdoe') or a directory "
                           "group name (e.g. 'CN=team,OU=Groups,DC=example,DC=com').")
    return member


def _summary(g: dict) -> dict:
    return {"name": g.get("name"), "description": g.get("description"),
            "roles": g.get("roles", []), "members": g.get("members", []),
            "member_count": len(g.get("members", []))}


def register(t: Registrar) -> None:
    @t.read
    async def list_groups(ctx: Context, folder: str = "") -> list[dict]:
        """List CloudBees RBAC groups at the root, or defined on a folder, with their roles and
        members (Jenkins user IDs and directory groups)."""
        return [_summary(g) for g in await _groups(jenkins_from(ctx), folder)]

    @t.read
    async def get_group(ctx: Context, name: str, folder: str = "") -> dict:
        """Get one RBAC group: roles, role assignments, members split into users and directory
        groups."""
        g = await _group(jenkins_from(ctx), folder, name)
        return {**_summary(g), "users": g.get("users", []), "directory_groups": g.get("groups", []),
                "roleAssignments": g.get("roleAssignments", [])}

    @t.destructive
    async def add_group_member(ctx: Context, group: str, member: str, folder: str = "") -> dict:
        """Add a user ID or directory group to an existing RBAC group, which grants that group's
        roles. Confirm with the user first. Re-reads the group to verify the change."""
        client = jenkins_from(ctx)
        member = _check_member(member)
        before = await _group(client, folder, group)
        if member in before.get("members", []):
            return {"group": group, "folder": folder or "/", "member": member,
                    "changed": False, "message": f"'{member}' is already a member."}
        await client.post(f"{_groups_path(folder)}/{quote(group, safe='')}/addMember",
                          params={"name": member})
        after = await _group(client, folder, group)
        if member not in after.get("members", []):
            raise JenkinsError(f"Jenkins accepted the request, but '{member}' is not listed in "
                               f"'{group}' afterwards. Check the member name and your permissions.")
        return {"group": group, "folder": folder or "/", "member": member, "changed": True,
                "roles_granted": after.get("roles", []), "member_count": len(after["members"])}

    @t.destructive
    async def remove_group_member(ctx: Context, group: str, member: str, folder: str = "") -> dict:
        """Remove a user ID or directory group from an RBAC group, which takes away that group's
        roles. Confirm with the user first. Re-reads the group to verify the change."""
        client = jenkins_from(ctx)
        member = _check_member(member)
        before = await _group(client, folder, group)
        if member not in before.get("members", []):
            return {"group": group, "folder": folder or "/", "member": member,
                    "changed": False, "message": f"'{member}' is not a member."}
        await client.post(f"{_groups_path(folder)}/{quote(group, safe='')}/removeMember",
                          params={"name": member})
        after = await _group(client, folder, group)
        if member in after.get("members", []):
            raise JenkinsError(f"Jenkins accepted the request, but '{member}' is still listed in "
                               f"'{group}'. Check your permissions.")
        return {"group": group, "folder": folder or "/", "member": member, "changed": True,
                "member_count": len(after.get("members", []))}
