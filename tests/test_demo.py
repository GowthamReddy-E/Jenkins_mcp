"""The setup demo SVGs in docs/demo must stay valid, up to date, complete and free of secrets."""

import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

DEMO_DIR = Path(__file__).resolve().parents[1] / "docs" / "demo"


def _generator():
    spec = importlib.util.spec_from_file_location("make_setup_demo", DEMO_DIR / "make_setup_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GEN = _generator()


@pytest.mark.parametrize("demo", list(GEN.DEMOS))
def test_demo_svg_is_up_to_date_and_valid(demo):
    svg = GEN.out_path(demo)
    assert svg.read_text(encoding="utf-8").replace("\r\n", "\n") == GEN.build(demo), (
        f"{svg.name} is stale: run `python docs/demo/make_setup_demo.py`"
    )
    assert ET.fromstring(GEN.build(demo)).tag.endswith("svg")


@pytest.mark.parametrize("demo,must_show", [
    ("setup-clone-cli", ["git clone", "claude mcp add jenkins --scope user", "claude mcp list"]),
    ("setup-json-config", ["brew install uv", '"command": "uvx"', "Jenkins_mcp.git@v0.3.0",
                           '"mcpServers"', "claude_desktop_config.json"]),
    ("setup-linux", ["sudo apt install -y python3.12", "https://astral.sh/uv/install.sh", "/.venv/bin/jenkins-mcp",
                     "~/.cursor/mcp.json", "update-ca-certificates", "Jenkins_mcp.git@v0.3.0"]),
    ("setup-windows", ["winget install -e --id Python.Python.3.12", "astral-sh.uv", "PS&gt; ",
                       "\\.venv\\Scripts\\jenkins-mcp.exe", "%APPDATA%\\Claude\\claude_desktop_config.json",
                       "where.exe uvx", "Jenkins_mcp.git@v0.3.0"]),
    ("setup-write-access", ["Precautions", "least-privilege", "JENKINS_TOOLSETS=insights,access",
                            "no JENKINS_READ_ONLY=true", "Allow this tool call?", "audit.jsonl",
                            "JENKINS_READ_ONLY=true"]),
])
def test_demo_covers_all_steps_with_placeholders_only(demo, must_show):
    text = GEN.build(demo)
    for snippet in ["1/4", "2/4", "3/4", "4/4", *must_show]:
        assert snippet.replace('"', "&quot;") in text or snippet in text, snippet
    assert "your-api-token" in text and "jenkins.example.com" in text
    assert "ghp_" not in text


def test_json_demo_pins_the_current_release():
    from jenkins_mcp import __version__
    assert f"Jenkins_mcp.git@v{__version__}" in GEN.build("setup-json-config")


@pytest.mark.parametrize("demo", list(GEN.DEMOS))
def test_static_frames_render(demo):
    for t in (1.0, 12.0, 20.0, 28.0):
        ET.fromstring(GEN.build(demo, at=t))
