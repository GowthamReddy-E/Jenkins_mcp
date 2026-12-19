import httpx
import pytest
import respx

from jenkins_mcp.client import JenkinsClient, JenkinsError, job_path
from jenkins_mcp.config import Settings


def make_client() -> JenkinsClient:
    return JenkinsClient(Settings(url="https://ci.test", username="u", api_token="t"))


def test_job_path_nested():
    assert job_path("team/backend/api") == "/job/team/job/backend/job/api"


def test_job_path_escapes_spaces():
    assert job_path("my job") == "/job/my%20job"


@respx.mock
async def test_get_json():
    respx.get("https://ci.test/job/a/api/json").mock(
        return_value=httpx.Response(200, json={"name": "a"})
    )
    client = make_client()
    assert (await client.get_json("/job/a"))["name"] == "a"
    await client.close()


@respx.mock
async def test_error_raises():
    respx.get("https://ci.test/job/missing/api/json").mock(return_value=httpx.Response(404))
    client = make_client()
    with pytest.raises(JenkinsError):
        await client.get_json("/job/missing")
    await client.close()
