"""Audit log: one JSON line per call of a tool that changes Jenkins (write or destructive).

Written to `JENKINS_AUDIT_LOG` (default ~/.jenkins-mcp/audit.jsonl, mode 0600) and to the
`jenkins_mcp.audit` logger (stderr, which MCP clients keep in their server logs). Secrets in the
arguments are redacted. Audit failures are reported on stderr but never block the tool.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import os
import re
from pathlib import Path
from typing import Any

log = logging.getLogger("jenkins_mcp.audit")

DEFAULT_PATH = "~/.jenkins-mcp/audit.jsonl"
_SECRET_KEY_RX = re.compile(r"pass(word|wd)?|pwd|secret|token|api[_-]?key|private[_-]?key|credential",
                            re.IGNORECASE)
MAX_VALUE_CHARS = 500


def redact(value: Any, key: str = "") -> Any:
    """Mask values under secret-looking keys; replace long strings (e.g. config_xml) by a
    length + hash, so the log shows *what* changed without storing big or sensitive blobs."""
    if key and _SECRET_KEY_RX.search(key):
        return "***"
    if isinstance(value, dict):
        return {k: redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v, key) for v in value]
    if isinstance(value, str) and len(value) > MAX_VALUE_CHARS:
        digest = hashlib.sha256(value.encode()).hexdigest()[:12]
        return f"<{len(value)} chars, sha256:{digest}>"
    return value


class AuditLog:
    def __init__(self, path: str | None, jenkins_url: str, user: str | None) -> None:
        self.path = None if not path or path.lower() in ("off", "none", "false", "0") else (
            Path(path).expanduser()
        )
        self.jenkins_url = jenkins_url
        self.user = user or "anonymous"

    def record(self, tool: str, args: dict[str, Any], *, outcome: str, duration_ms: int,
               error: str | None = None) -> dict:
        entry = {
            "ts": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "tool": tool, "jenkins": self.jenkins_url, "user": self.user,
            "args": redact(args), "outcome": outcome, "duration_ms": duration_ms,
        }
        if error:
            entry["error"] = error[:300]
        line = json.dumps(entry, ensure_ascii=False, default=str)
        log.info("AUDIT %s", line)
        if self.path is not None:
            try:
                self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
                with os.fdopen(fd, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
            except OSError as e:
                log.warning("could not write audit log %s: %s", self.path, e)
        return entry
