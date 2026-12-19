"""The setup demo SVG in docs/demo must stay valid, complete and free of real secrets."""

import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SVG = ROOT / "docs" / "demo" / "setup-demo.svg"


def _generator():
    spec = importlib.util.spec_from_file_location("make_setup_demo", SVG.with_name("make_setup_demo.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_demo_svg_is_up_to_date_and_valid():
    gen = _generator()
    assert SVG.read_text(encoding="utf-8").replace("\r\n", "\n") == gen.build(), (
        "docs/demo/setup-demo.svg is stale: run `python docs/demo/make_setup_demo.py`"
    )
    root = ET.fromstring(gen.build())
    assert root.tag.endswith("svg")


def test_demo_covers_all_steps_with_placeholders_only():
    text = _generator().build()
    for step in ("1/4", "2/4", "3/4", "4/4", "claude mcp add jenkins --scope user", "claude mcp list"):
        assert step in text
    assert "your-api-token" in text and "jenkins.example.com" in text
    assert "ghp_" not in text


def test_static_frames_render():
    gen = _generator()
    for t in (1.0, 12.0, 25.0, 35.0):
        ET.fromstring(gen.build(at=t))
