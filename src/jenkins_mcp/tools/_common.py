"""Shared helpers for tool modules."""

from __future__ import annotations

import asyncio
import contextlib
import functools
import time
from collections.abc import Awaitable, Callable, Iterable
from typing import Any, TypeVar

from mcp.server.mcpserver import Context, MCPServer
from mcp_types import ToolAnnotations

from jenkins_mcp.audit import AuditLog
from jenkins_mcp.client import JenkinsClient, JenkinsError

MAX_TEXT_CHARS = 20_000
MAX_PARALLEL_REQUESTS = 8
MIN_POLL_SECONDS = 2.0
DEFAULT_POLL_SECONDS = 5.0
MAX_WAIT_SECONDS = 900

_READ = ToolAnnotations(read_only_hint=True, open_world_hint=True)
_WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True)
_DESTRUCTIVE = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=True)

T = TypeVar("T")


def jenkins_from(ctx: Context) -> JenkinsClient:
    """Fetch the shared JenkinsClient from the server lifespan context."""
    return ctx.request_context.lifespan_context.jenkins


def truncate(text: str, max_chars: int = MAX_TEXT_CHARS, tail: bool = True) -> str:
    if len(text) <= max_chars:
        return text
    if tail:
        return f"...[truncated {len(text) - max_chars} chars]...\n" + text[-max_chars:]
    return text[:max_chars] + f"\n...[truncated {len(text) - max_chars} chars]..."


# ---- compact output ---------------------------------------------------------------------------

def short_class(cls: str) -> str:
    """'org.jenkinsci.plugins.workflow.job.WorkflowJob' -> 'WorkflowJob'."""
    return cls.rsplit(".", 1)[-1].rsplit("$", 1)[-1]


def compact(value: Any, base_url: str = "") -> Any:
    """Shrink Jenkins API data before it reaches the model (fewer tokens, same information):
    `_class` -> short `type`; drop null / empty-string / empty-dict values; absolute Jenkins
    URLs -> relative paths; drop `url` (and a redundant `name`) when `fullName` identifies the item.
    """
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        full_name = value.get("fullName")
        for k, v in value.items():
            if k == "_class":
                if isinstance(v, str) and "type" not in value:
                    out["type"] = short_class(v)
                continue
            if full_name and (k == "url" or (k == "name" and v == full_name.rsplit("/", 1)[-1])):
                continue
            v = compact(v, base_url)
            if v is None or v == "" or v == {}:
                continue
            out[k] = v
        return out
    if isinstance(value, list):
        items = (compact(v, base_url) for v in value)
        return [v for v in items if v is not None and v != {}]
    if isinstance(value, str) and base_url and value.startswith(base_url + "/"):
        return value[len(base_url) + 1:] or "/"
    return value


def _compacting(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        result = await fn(*args, **kwargs)
        if isinstance(result, (dict, list)):
            ctx = kwargs.get("ctx") or next((a for a in args if isinstance(a, Context)), None)
            return compact(result, jenkins_from(ctx).base_url if ctx else "")
        return result

    return wrapper


def _audited(fn: Callable[..., Awaitable[Any]], audit: AuditLog) -> Callable[..., Awaitable[Any]]:
    """Record every call (arguments, outcome, duration) of a tool that changes Jenkins."""
    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        call_args = {k: v for k, v in kwargs.items() if not isinstance(v, Context)}
        start = time.monotonic()
        try:
            result = await fn(*args, **kwargs)
        except Exception as e:
            audit.record(fn.__name__, call_args, outcome="error", error=str(e),
                         duration_ms=round((time.monotonic() - start) * 1000))
            raise
        audit.record(fn.__name__, call_args, outcome="ok",
                     duration_ms=round((time.monotonic() - start) * 1000))
        return result

    return wrapper


# ---- concurrency / waiting --------------------------------------------------------------------

async def gather_limited(
    coros: Iterable[Awaitable[T]], limit: int = MAX_PARALLEL_REQUESTS, return_exceptions: bool = False
) -> list[T | BaseException]:
    """Like asyncio.gather (results in input order) but at most `limit` requests at a time,
    so a big fan-out does not overload Jenkins."""
    sem = asyncio.Semaphore(limit)

    async def run(c: Awaitable[T]) -> T:
        async with sem:
            return await c

    return await asyncio.gather(*(run(c) for c in coros), return_exceptions=return_exceptions)


async def wait_for_build(
    ctx: Context, *, queue_id: int | None = None, build_path: str | None = None,
    timeout_seconds: float = 300, poll_seconds: float | None = None,
) -> dict:
    """Poll a queue item until its build starts, then the build until it finishes.
    Reports progress to the client while waiting. Returns a summary dict."""
    client = jenkins_from(ctx)
    timeout = max(0.0, min(float(timeout_seconds), MAX_WAIT_SECONDS))
    poll = max(MIN_POLL_SECONDS, DEFAULT_POLL_SECONDS if poll_seconds is None else poll_seconds)
    start = time.monotonic()

    def elapsed() -> float:
        return time.monotonic() - start

    async def progress(msg: str) -> None:
        with contextlib.suppress(Exception):  # progress is best-effort
            await ctx.report_progress(min(elapsed(), timeout), timeout or None, msg)

    if queue_id is not None:
        while True:
            item = await client.get_json(
                f"/queue/item/{queue_id}", tree="cancelled,why,executable[number,url]"
            )
            if item.get("cancelled"):
                return {"state": "cancelled", "queue_id": queue_id, "waited_s": round(elapsed())}
            if item.get("executable"):
                build_path = client.path_from_url(item["executable"]["url"])
                break
            if elapsed() >= timeout:
                return {"state": "queued", "timed_out": True, "queue_id": queue_id,
                        "why": item.get("why"), "waited_s": round(elapsed())}
            await progress(f"Queued: {item.get('why') or 'waiting'}")
            await asyncio.sleep(poll)

    if not build_path:
        raise JenkinsError("Nothing to wait for: pass a queue_id or a job and build number.")
    while True:
        b = await client.get_json(build_path, tree="number,result,building,duration,url")
        if not b.get("building") and b.get("result") is not None:
            return {"state": "finished", "number": b.get("number"), "result": b.get("result"),
                    "duration_s": round((b.get("duration") or 0) / 1000), "url": b.get("url"),
                    "waited_s": round(elapsed())}
        if elapsed() >= timeout:
            return {"state": "building", "timed_out": True, "number": b.get("number"),
                    "url": b.get("url"), "waited_s": round(elapsed())}
        await progress(f"Build #{b.get('number')} running")
        await asyncio.sleep(poll)


# ---- registration -----------------------------------------------------------------------------

class Registrar:
    """Registers tools with the right annotations and compact output; skips write tools in
    read-only mode; audits every write/destructive call."""

    def __init__(self, mcp: MCPServer, read_only: bool, audit: AuditLog | None = None) -> None:
        self._mcp = mcp
        self._read_only = read_only
        self._audit = audit

    def _add(self, fn: Callable[..., Any], annotations: ToolAnnotations,
             audited: bool = False) -> Callable[..., Any]:
        wrapped = _audited(fn, self._audit) if audited and self._audit else fn
        self._mcp.tool(annotations=annotations)(_compacting(wrapped))
        return fn

    def read(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        return self._add(fn, _READ)

    def write(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        return fn if self._read_only else self._add(fn, _WRITE, audited=True)

    def destructive(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        return fn if self._read_only else self._add(fn, _DESTRUCTIVE, audited=True)
