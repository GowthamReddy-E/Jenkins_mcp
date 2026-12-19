"""Shared helpers for tool modules."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp_types import ToolAnnotations

from jenkins_mcp.client import JenkinsClient

MAX_TEXT_CHARS = 20_000

_READ = ToolAnnotations(read_only_hint=True, open_world_hint=True)
_WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True)
_DESTRUCTIVE = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=True)


def jenkins_from(ctx: Context) -> JenkinsClient:
    """Fetch the shared JenkinsClient from the server lifespan context."""
    return ctx.request_context.lifespan_context.jenkins


def truncate(text: str, max_chars: int = MAX_TEXT_CHARS, tail: bool = True) -> str:
    if len(text) <= max_chars:
        return text
    if tail:
        return f"...[truncated {len(text) - max_chars} chars]...\n" + text[-max_chars:]
    return text[:max_chars] + f"\n...[truncated {len(text) - max_chars} chars]..."


class Registrar:
    """Registers tools with the right annotations; skips write tools in read-only mode."""

    def __init__(self, mcp: MCPServer, read_only: bool) -> None:
        self._mcp = mcp
        self._read_only = read_only

    def read(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        return self._mcp.tool(annotations=_READ)(fn)

    def write(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        return fn if self._read_only else self._mcp.tool(annotations=_WRITE)(fn)

    def destructive(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        return fn if self._read_only else self._mcp.tool(annotations=_DESTRUCTIVE)(fn)
