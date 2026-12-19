import pytest


@pytest.fixture(autouse=True)
def _isolated_audit_log(tmp_path, monkeypatch):
    """Never let tests write into the developer's real ~/.jenkins-mcp/audit.jsonl."""
    path = tmp_path / "audit.jsonl"
    monkeypatch.setenv("JENKINS_AUDIT_LOG", str(path))
    return path
