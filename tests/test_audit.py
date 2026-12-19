"""Audit log: every write/destructive call is recorded with secrets redacted; reads are not."""

import json
import os
import re
import stat
import sys
from pathlib import Path

import httpx
import respx
from mcp import Client

from jenkins_mcp import __version__
from jenkins_mcp.audit import AuditLog, redact
from tests.test_tools import J, server


def _entries(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


@respx.mock
async def test_write_calls_are_audited_reads_are_not(_isolated_audit_log):
    respx.get(f"{J}/api/json").mock(return_value=httpx.Response(200, json={"jobs": []}))
    respx.post(f"{J}/job/a/buildWithParameters").mock(return_value=httpx.Response(201))
    async with Client(server()) as c:
        await c.call_tool("list_jobs", {})
        await c.call_tool("trigger_build", {"name": "a",
                                            "parameters": {"ENV": "qa", "DB_PASSWORD": "hunter2"}})
    [e] = _entries(_isolated_audit_log)
    assert e["tool"] == "trigger_build" and e["outcome"] == "ok"
    assert e["user"] == "u" and e["jenkins"] == J
    assert e["args"]["parameters"] == {"ENV": "qa", "DB_PASSWORD": "***"}
    assert "hunter2" not in _isolated_audit_log.read_text()


@respx.mock
async def test_failed_write_is_audited_with_error(_isolated_audit_log):
    respx.post(f"{J}/job/a/doDelete").mock(return_value=httpx.Response(403))
    async with Client(server()) as c:
        r = await c.call_tool("delete_job", {"name": "a"})
    assert r.is_error
    [e] = _entries(_isolated_audit_log)
    assert e["tool"] == "delete_job" and e["outcome"] == "error" and "403" in e["error"]


@respx.mock
async def test_large_values_are_hashed(_isolated_audit_log):
    respx.post(f"{J}/job/a/config.xml").mock(return_value=httpx.Response(200))
    xml = "<project>" + "x" * 2000 + "</project>"
    async with Client(server()) as c:
        await c.call_tool("update_job_config", {"name": "a", "config_xml": xml})
    [e] = _entries(_isolated_audit_log)
    assert e["args"]["config_xml"].startswith(f"<{len(xml)} chars, sha256:")


def test_redact_nested_and_case_insensitive():
    assert redact({"a": {"ApiToken": "x", "list": [{"secret_key": 1}]}, "name": "ok"}) == {
        "a": {"ApiToken": "***", "list": [{"secret_key": "***"}]}, "name": "ok"}


def test_audit_off_writes_no_file(tmp_path):
    log = AuditLog("off", J, "u")
    log.record("x", {}, outcome="ok", duration_ms=1)
    assert log.path is None and not list(tmp_path.iterdir())


def test_audit_file_is_private(tmp_path):
    path = tmp_path / "sub" / "audit.jsonl"
    AuditLog(str(path), J, None).record("x", {}, outcome="ok", duration_ms=1)
    assert _entries(path)[0]["user"] == "anonymous"
    if sys.platform != "win32":
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_versions_in_sync():
    # regex, not tomllib: tomllib needs Python 3.11+ and CI also runs 3.10
    text = (Path(__file__).parents[1] / "pyproject.toml").read_text()
    assert re.search(r'^version = "([^"]+)"', text, re.MULTILINE).group(1) == __version__
