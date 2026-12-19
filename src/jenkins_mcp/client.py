"""Thin async wrapper around the Jenkins REST API."""

from __future__ import annotations

import ssl
from typing import Any
from urllib.parse import quote

import httpx
import truststore
from mcp.server.mcpserver.exceptions import ToolError

from jenkins_mcp.config import Settings


class JenkinsError(ToolError):
    """Raised when Jenkins returns an error or cannot be reached.

    Subclasses the SDK's ToolError so the message (with its VPN / TLS / auth hints) is
    shown to the model. Other exceptions are reduced to a generic "Error executing tool".
    """

    def __init__(self, message: str, *, status: int | None = None, body: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.body = body


def job_path(name: str) -> str:
    """Convert 'folder/sub/job' into Jenkins' '/job/folder/job/sub/job/job' URL path."""
    parts = [p for p in name.strip("/").split("/") if p]
    return "".join(f"/job/{quote(p, safe='')}" for p in parts)


def _is_tls_error(exc: BaseException) -> bool:
    """True if a connection error was caused by certificate verification (any OS wording)."""
    err: BaseException | None = exc
    while err is not None:
        msg = str(err).lower()
        if isinstance(err, ssl.SSLError) or "certificate" in msg or "ssl" in msg:
            return True
        err = err.__cause__ or err.__context__
    return False


def build_ssl_verify(settings: Settings) -> ssl.SSLContext | bool:
    """Choose TLS verification: OS trust store (default), plus an optional CA bundle, or off."""
    if not settings.verify_ssl:
        return False
    ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if settings.ca_bundle:
        ctx.load_verify_locations(cafile=str(settings.ca_bundle))
    return ctx


class JenkinsClient:
    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            auth=settings.auth,
            verify=build_ssl_verify(settings),
            timeout=settings.timeout,
            follow_redirects=True,
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            resp = await self._client.request(method, path, **kwargs)
        except httpx.ConnectError as e:
            if _is_tls_error(e):
                raise JenkinsError(
                    f"TLS certificate of {self._base_url} is not trusted. Install your company CA "
                    "in the OS trust store, set JENKINS_CA_BUNDLE, or (last resort) "
                    "JENKINS_VERIFY_SSL=false."
                ) from e
            raise JenkinsError(
                f"Cannot reach Jenkins at {self._base_url}. If it is an internal server, "
                f"check that your VPN is connected. ({e})"
            ) from e
        except httpx.TimeoutException as e:
            raise JenkinsError(f"Timed out talking to {self._base_url} ({e})") from e
        if resp.status_code >= 400:
            hint = {
                401: " (check JENKINS_USERNAME / JENKINS_API_TOKEN)",
                403: " (your Jenkins user, or anonymous, lacks permission for this)",
                404: " (job or build not found; nested jobs use 'folder/job')",
            }.get(resp.status_code, "")
            raise JenkinsError(
                f"{method} {path} failed: {resp.status_code}{hint} {resp.text[:300]}",
                status=resp.status_code,
                body=resp.text,
            )
        return resp

    async def get(self, path: str, **kwargs: Any) -> httpx.Response:
        return await self._request("GET", path, **kwargs)

    async def get_json(self, path: str, **params: Any) -> Any:
        resp = await self._request("GET", f"{path.rstrip('/')}/api/json", params=params or None)
        return resp.json()

    async def get_text(self, path: str, **params: Any) -> str:
        return (await self._request("GET", path, params=params or None)).text

    async def post(self, path: str, **kwargs: Any) -> httpx.Response:
        # API-token auth does not need a CSRF crumb on Jenkins >= 2.96.
        return await self._request("POST", path, **kwargs)
