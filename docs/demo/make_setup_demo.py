"""Generate docs/demo/setup-demo.svg: an animated terminal walkthrough of installing the server
and adding it to Claude Code. Pure Python, no dependencies; rerun after changing SCENES.

    python docs/demo/make_setup_demo.py            # writes the animated SVG
    python docs/demo/make_setup_demo.py --at 12.5  # static frame at t=12.5s (for checking layout)
"""

from __future__ import annotations

import argparse
from html import escape
from pathlib import Path

W, H = 900, 520
PAD_X, TOP, LINE_H = 24, 70, 22
CHAR_W = 8.6           # approx. width of one character; only used for the typing speed
FONT_SIZE = 14
TYPE_CPS = 38          # typing speed (chars/second)
OUT_GAP = 0.35         # pause before each output line
SCENE_HOLD = 3.2       # time a finished scene stays on screen

COLORS = {"cmd": "#e6edf3", "prompt": "#3fb950", "out": "#8b949e", "ok": "#3fb950",
          "note": "#d2a8ff", "tool": "#79c0ff", "warn": "#e3b341", "dim": "#6e7681"}

# Each scene: (title, [(kind, text), ...]). kind "cmd" is typed after a "$ " prompt; "ask" is typed
# after "> "; everything else appears as output.
SCENES = [
    ("1/4  Install (Python 3.11+)", [
        ("cmd", "git clone https://github.com/GowthamReddy-E/Jenkins_mcp.git"),
        ("cmd", "cd Jenkins_mcp"),
        ("cmd", "python3.12 -m venv .venv"),
        ("cmd", ".venv/bin/pip install -e ."),
        ("ok", "Successfully installed jenkins-mcp-0.1.0"),
    ]),
    ("2/4  Create a Jenkins API token", [
        ("note", "# In Jenkins (browser):"),
        ("note", "#   your user (top right)  ->  Security  ->  API Token  ->  Add new token"),
        ("note", "#   name it e.g. 'claude-mcp'  ->  Generate  ->  copy the token"),
        ("dim", ""),
        ("warn", "# Keep it secret: never commit it. Put it only in your MCP client config."),
    ]),
    ("3/4  Register with Claude Code", [
        ("cmd", "claude mcp add jenkins --scope user \\"),
        ("cont", "    -e JENKINS_URL=https://jenkins.example.com \\"),
        ("cont", "    -e JENKINS_USERNAME=your-username \\"),
        ("cont", "    -e JENKINS_API_TOKEN=your-api-token \\"),
        ("cont", "    -e JENKINS_READ_ONLY=true \\"),
        ("cont", '    -- "$(pwd)/.venv/bin/jenkins-mcp"'),
        ("out", "Added stdio MCP server jenkins to user config"),
        ("cmd", "claude mcp list"),
        ("ok", "jenkins: ~/Jenkins_mcp/.venv/bin/jenkins-mcp - ✔ Connected"),
    ]),
    ("4/4  Ask Claude about Jenkins (new session, any folder)", [
        ("cmd", "claude"),
        ("ask", "Why did the last build of team/api fail?"),
        ("tool", "● jenkins - analyze_build_failure (job: \"team/api\")"),
        ("out", "  ⎿  #42 FAILURE, 34s on agent linux-01, failed at checkout"),
        ("cmd2", "Root cause: git fetch was rejected: \"fatal: Authentication failed\"."),
        ("cmd2", "The job's Git credential has expired or been revoked."),
        ("cmd2", "Fix: rotate that credential in Jenkins, then re-run the build."),
        ("dim", ""),
        ("dim", "Tip: /mcp lists the tools; /mcp__jenkins__investigate_failure is a ready-made prompt."),
    ]),
]


TYPED = ("cmd", "ask", "cont")


def timeline() -> tuple[list[dict], float]:
    """Compute start/end times of every line and scene."""
    items, t = [], 0.6
    for si, (title, lines) in enumerate(SCENES):
        scene_start, y = t, TOP
        scene_items = [{"kind": "title", "text": title, "scene": si, "y": H - 22,
                        "start": scene_start, "type_end": scene_start}]
        for kind, text in lines:
            typed = kind in TYPED
            start = t + (0.25 if typed else OUT_GAP)
            dur = len(text) / TYPE_CPS if typed else 0
            scene_items.append({"kind": kind, "text": text, "scene": si, "y": y,
                                "start": start, "type_end": start + dur})
            t = start + dur + (0.15 if kind == "cont" else 0.3 if typed else 0.1)
            y += LINE_H
        t += SCENE_HOLD
        for it in scene_items:
            it["end"] = t
        items += scene_items
        t += 0.4  # blank screen between scenes
    return items, t


def line_svg(it: dict, idx: int) -> tuple[str, str]:
    """Return (defs, body) for one line."""
    kind, text, y = it["kind"], it["text"], it["y"]
    if kind == "title":
        body = (f'<text x="{W / 2}" y="{y}" text-anchor="middle" class="t title">'
                f'{escape(text)}</text>')
        return "", body
    prefix = {"cmd": "$ ", "ask": "> "}.get(kind, "")
    color = COLORS.get({"cont": "cmd", "ask": "cmd", "cmd2": "cmd"}.get(kind, kind), COLORS["cmd"])
    parts = []
    if prefix:
        pc = COLORS["prompt"] if kind == "cmd" else COLORS["tool"]
        parts.append(f'<tspan fill="{pc}">{escape(prefix)}</tspan>')
    parts.append(f'<tspan fill="{color}">{escape(text)}</tspan>')
    if kind not in TYPED:  # output appears at once: no clip, so no font can ever cut it off
        return "", f'<text x="{PAD_X}" y="{y}" class="t l{idx}">{"".join(parts)}</text>'
    # Typed lines are revealed by a growing clip at ~CHAR_W per character, which opens to the full
    # window width when typing ends, so wider fonts are never truncated.
    clip = (f'<clipPath id="c{idx}"><rect class="r{idx}" x="{PAD_X - 2}" y="{y - 16}" height="22" '
            f'width="{W}"/></clipPath>')
    body = f'<text x="{PAD_X}" y="{y}" class="t l{idx}" clip-path="url(#c{idx})">{"".join(parts)}</text>'
    return clip, body


def build(at: float | None = None) -> str:
    items, total = timeline()
    defs, bodies, css = [], [], []

    def p(seconds: float) -> str:  # time -> keyframe percentage of the loop
        return f"{100 * seconds / total:.3f}%"

    for i, it in enumerate(items):
        d, b = line_svg(it, i)
        typed = it["kind"] in TYPED
        prefix_chars = 2 if it["kind"] in ("cmd", "ask") else 0
        full = (prefix_chars + len(it["text"])) * CHAR_W + 4  # end of typing (approx.)
        if at is not None:  # static frame
            if not (it["start"] <= at < it["end"]):
                continue
            if typed and at < it["type_end"]:
                frac = (at - it["start"]) / max(it["type_end"] - it["start"], 1e-6)
                d = d.replace(f'width="{W}"', f'width="{prefix_chars * CHAR_W + frac * (full - prefix_chars * CHAR_W):.1f}"')
            defs.append(d)
            bodies.append(b)
            continue
        defs.append(d)
        bodies.append(b)
        css.append(f"@keyframes v{i}{{0%,{p(it['start'] - 0.001)}{{opacity:0}}{p(it['start'])},"
                   f"{p(it['end'] - 0.001)}{{opacity:1}}{p(it['end'])},100%{{opacity:0}}}}"
                   f".l{i}{{opacity:0;animation:v{i} {total:.2f}s linear infinite}}")
        if typed:
            w0 = prefix_chars * CHAR_W
            css.append(f"@keyframes w{i}{{0%,{p(it['start'])}{{width:{w0:.1f}px}}"
                       f"{p(it['type_end'] - 0.001)}{{width:{full:.1f}px}}"
                       f"{p(it['type_end'])},100%{{width:{W}px}}}}"
                       f".r{i}{{animation:w{i} {total:.2f}s linear infinite}}")
    style = (
        ".t{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace;"
        f"font-size:{FONT_SIZE}px;white-space:pre}}"
        ".title{fill:#e6edf3;font-weight:600;font-size:15px}" + "".join(css)
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Animated walkthrough: install the Jenkins MCP server and add it to Claude Code">
<title>Jenkins MCP setup: install, create API token, claude mcp add, ask a question</title>
<style>{style}</style>
<defs>{"".join(defs)}</defs>
<rect width="{W}" height="{H}" rx="10" fill="#0d1117"/>
<rect width="{W}" height="36" rx="10" fill="#161b22"/><rect y="26" width="{W}" height="10" fill="#161b22"/>
<circle cx="22" cy="18" r="6" fill="#ff5f57"/><circle cx="42" cy="18" r="6" fill="#febc2e"/><circle cx="62" cy="18" r="6" fill="#28c840"/>
<text x="{W / 2}" y="23" text-anchor="middle" class="t" fill="#8b949e" style="font-size:13px">Jenkins MCP: setup in 4 steps</text>
<rect x="0" y="{H - 44}" width="{W}" height="44" fill="#161b22"/><rect x="0" y="{H - 44}" width="{W}" height="1" fill="#30363d"/>
{chr(10).join(bodies)}
</svg>
"""


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--at", type=float, help="write a static frame at this time (seconds)")
    ap.add_argument("-o", "--out", default=str(Path(__file__).with_name("setup-demo.svg")))
    a = ap.parse_args()
    Path(a.out).write_text(build(a.at), encoding="utf-8")
    items, total = timeline()
    print(f"wrote {a.out} ({Path(a.out).stat().st_size} bytes, loop {total:.1f}s)")
