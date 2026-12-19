import ssl

import pytest
from pydantic import ValidationError

from jenkins_mcp.client import build_ssl_verify
from jenkins_mcp.config import Settings


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for var in ("USERNAME", "API_TOKEN", "VERIFY_SSL", "CA_BUNDLE"):
        monkeypatch.delenv(f"JENKINS_{var}", raising=False)


def settings(**kw) -> Settings:
    return Settings(_env_file=None, url="https://ci.test", **kw)


def test_anonymous_access_allowed():
    assert settings().auth is None


def test_authenticated():
    assert settings(username="u", api_token="t").auth == ("u", "t")


@pytest.mark.parametrize("kw", [{"username": "u"}, {"api_token": "t"}])
def test_partial_credentials_rejected(kw):
    with pytest.raises(ValidationError, match="both"):
        settings(**kw)


def test_missing_ca_bundle_rejected(tmp_path):
    with pytest.raises(ValidationError, match="CA_BUNDLE"):
        settings(ca_bundle=tmp_path / "nope.pem")


def test_verify_disabled():
    assert build_ssl_verify(settings(verify_ssl=False)) is False


def test_verify_uses_os_trust_store():
    assert isinstance(build_ssl_verify(settings()), ssl.SSLContext)
