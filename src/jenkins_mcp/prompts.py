"""MCP prompts: ready-made workflows that clients show as slash commands
(in Claude Code: /mcp__jenkins__investigate_failure etc.)."""

from mcp.server.mcpserver import MCPServer


def register_prompts(mcp: MCPServer) -> None:
    @mcp.prompt(title="Investigate a failed build")
    def investigate_failure(job: str, build: str = "lastBuild") -> str:
        """Find the root cause of a failed Jenkins build and suggest a fix."""
        return (
            f"Investigate why build '{build}' of Jenkins job '{job}' failed.\n"
            f"1. Call analyze_build_failure(job='{job}', number='{build}').\n"
            "2. If the cause is unclear or this looks like a regression, call compare_builds for "
            "the same job to see what changed since the last success.\n"
            "3. Only if still unclear, dig deeper with get_stage_log or search_build_log.\n"
            "Answer with: **Root cause** (1-2 sentences), **Evidence** (the key log lines or "
            "failing tests), **Fix** (concrete steps), **Confidence** (high/medium/low). "
            "Do not print credentials or tokens."
        )

    @mcp.prompt(title="Folder health report")
    def folder_health(folder: str = "") -> str:
        """Summarize what's broken in a Jenkins folder (or the whole server)."""
        where = f"folder '{folder}'" if folder else "the whole Jenkins"
        return (
            f"Give a health report for {where}.\n"
            f"1. Call list_failing_jobs(folder='{folder}').\n"
            "2. For up to 3 failing jobs (prefer ones not under an 'Archive' folder), call "
            "analyze_build_failure and note the cause in one line each.\n"
            "3. Group jobs that fail for the same reason.\n"
            "Answer as a short table: job, status, likely cause, then a 2-line overall summary."
        )

    @mcp.prompt(title="Jenkins server health")
    def jenkins_health() -> str:
        """Check the Jenkins server: version, queue, agents, plugin updates."""
        return (
            "Check the health of this Jenkins server using get_server_info, get_queue, "
            "list_nodes and list_plugins(only_updates=true) (skip a step if the tool is not "
            "available). Report: version and whether it's quieting down; queue length and items "
            "stuck the longest; offline agents (with reasons) and executor usage; number of "
            "plugins with updates. End with up to 3 recommended actions."
        )
