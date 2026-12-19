"""Plugin tools: inspect, install/update, enable/disable (most need admin permission)."""

import re
from xml.sax.saxutils import quoteattr

from mcp.server.mcpserver import Context

from jenkins_mcp.client import JenkinsError
from jenkins_mcp.tools._common import Registrar, jenkins_from

PLUGIN_FIELDS = "shortName,longName,version,active,enabled,hasUpdate,pinned,bundled,deleted"
_NAME_RX = re.compile(r"^[A-Za-z0-9_.-]+$")
_VERSION_RX = re.compile(r"^(latest|[A-Za-z0-9_.+-]+)$")


def _check_name(name: str) -> str:
    if not _NAME_RX.match(name):
        raise JenkinsError(f"Invalid plugin id {name!r}; use the short name, e.g. 'git'.")
    return name


def register(t: Registrar) -> None:
    @t.read
    async def list_plugins(
        ctx: Context, only_updates: bool = False, query: str = ""
    ) -> list[dict]:
        """List installed plugins with versions. Filter to plugins with available updates
        (`only_updates`) or by a substring of the id/name (`query`). Usually needs admin."""
        data = await jenkins_from(ctx).get_json("/pluginManager", tree=f"plugins[{PLUGIN_FIELDS}]")
        plugins = data.get("plugins", [])
        if only_updates:
            plugins = [p for p in plugins if p.get("hasUpdate")]
        if query:
            q = query.lower()
            plugins = [
                p for p in plugins
                if q in p.get("shortName", "").lower() or q in (p.get("longName") or "").lower()
            ]
        return sorted(plugins, key=lambda p: p.get("shortName", ""))

    @t.read
    async def get_plugin(ctx: Context, name: str) -> dict:
        """Get one installed plugin's details: version, state, dependencies, required Jenkins
        version, and which installed plugins depend on it."""
        _check_name(name)
        data = await jenkins_from(ctx).get_json(
            "/pluginManager",
            tree=f"plugins[{PLUGIN_FIELDS},url,requiredCoreVersion,"
            "dependencies[shortName,version,optional]]",
        )
        plugins = data.get("plugins", [])
        match = next((p for p in plugins if p.get("shortName") == name), None)
        if match is None:
            raise JenkinsError(f"Plugin '{name}' is not installed (or you lack admin permission).")
        match["dependents"] = sorted(
            p["shortName"] for p in plugins
            if any(d.get("shortName") == name for d in p.get("dependencies", []))
        )
        return match

    @t.read
    async def get_plugin_install_status(ctx: Context) -> dict:
        """Show progress of plugin installs/updates started by install_plugin, and whether
        Jenkins must restart to finish them."""
        data = await jenkins_from(ctx).get_json("/updateCenter", depth=1)
        jobs = [
            {
                "id": j.get("id"),
                "plugin": j.get("name") or (j.get("plugin") or {}).get("name"),
                "type": (j.get("_class") or "").rsplit("$", 1)[-1],
                "status": (j.get("status") or {}).get("type"),
                "error": j.get("errorMessage"),
            }
            for j in data.get("jobs", [])
            if "Install" in (j.get("_class") or "")
        ]
        return {
            "restartRequiredForCompletion": data.get("restartRequiredForCompletion"),
            "jobs": jobs[-50:],
        }

    @t.destructive
    async def install_plugin(ctx: Context, name: str, version: str = "latest") -> str:
        """Install (or update) a plugin and its dependencies from the update center.
        Needs admin permission. Some plugins only take effect after a Jenkins restart;
        check get_plugin_install_status afterwards."""
        _check_name(name)
        if not _VERSION_RX.match(version):
            raise JenkinsError(f"Invalid version {version!r}; use 'latest' or e.g. '5.2.1'.")
        body = f"<jenkins><install plugin={quoteattr(f'{name}@{version}')} /></jenkins>"
        await jenkins_from(ctx).post(
            "/pluginManager/installNecessaryPlugins",
            content=body, headers={"Content-Type": "text/xml"},
        )
        return (
            f"Install of '{name}@{version}' requested. Use get_plugin_install_status to follow "
            "progress and see whether a restart is required."
        )

    @t.write
    async def enable_plugin(ctx: Context, name: str) -> str:
        """Enable a disabled plugin (takes effect after a Jenkins restart). Needs admin."""
        await jenkins_from(ctx).post(f"/pluginManager/plugin/{_check_name(name)}/makeEnabled")
        return f"Plugin '{name}' enabled; restart Jenkins for it to take effect."

    @t.destructive
    async def disable_plugin(ctx: Context, name: str) -> str:
        """Disable a plugin (takes effect after a Jenkins restart). Jobs using it may break.
        Needs admin. Check get_plugin's `dependents` first."""
        await jenkins_from(ctx).post(f"/pluginManager/plugin/{_check_name(name)}/makeDisabled")
        return f"Plugin '{name}' disabled; restart Jenkins for it to take effect."
