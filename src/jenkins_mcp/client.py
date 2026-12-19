"""Thin async wrapper around the Jenkins REST API."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx

from jenkins_mcp.config import Settings


class JenkinsError(Exception):
    """Raised when Jenkins returns an error response."""


def job_path(name: str) -> str:
    """Convert 'folder/sub/job' into Jenkins' '/job/folder/job/sub/job/job' URL path."""
    parts = [p for p in name.strip("/").split("/") if p]
    return "".join(f"/job/{quote(p, safe='')}" for p in parts)


class JenkinsClient:
    def __init__(self, settings: Settings) -> None:
        self._client = httpx.AsyncClient(
            base_url=settings.url.rstrip("/"),
            auth=(settings.username, settings.api_token.get_secret_value()),
            verify=settings.verify_ssl,
            timeout=settings.timeout,
            follow_redirects=True,
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        resp = await self._client.request(method, path, **kwargs)
        if resp.status_code >= 400:
            raise JenkinsError(f"{method} {path} failed: {resp.status_code} {resp.text[:300]}")
        return resp

    async def get_json(self, path: str, **params: Any) -> Any:
        resp = await self._request("GET", f"{path.rstrip('/')}/api/json", params=params or None)
        return resp.json()

    async def get_text(self, path: str) -> str:
        return (await self._request("GET", path)).text

    async def post(self, path: str, **kwargs: Any) -> httpx.Response:
        # API-token auth does not need a CSRF crumb on Jenkins >= 2.96.
        return await self._request("POST", path, **kwargs)
