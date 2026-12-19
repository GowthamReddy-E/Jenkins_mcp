"""Generate the animated setup walkthroughs in docs/demo/ (one SVG per entry in DEMOS).
Pure Python, no dependencies; rerun after changing the scenes.

    python docs/demo/make_setup_demo.py                                   # writes all demos
    python docs/demo/make_setup_demo.py --demo setup-json-config --at 20 -o /tmp/f.svg  # static frame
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
CODE_GAP = 0.12        # pause before each line of file content
SCENE_HOLD = 3.2       # time a finished scene stays on screen

COLORS = {"cmd": "#e6edf3", "prompt": "#3fb950", "out": "#8b949e", "ok": "#3fb950",
          "note": "#d2a8ff", "tool": "#79c0ff", "warn": "#e3b341", "dim": "#6e7681",
          "code": "#a5d6ff"}

# Each scene: (title, [(kind, text), ...]). kind "cmd" is typed after a "$ " prompt; "ask" is typed
# after "> "; everything else appears as output ("code" = file content).
TOKEN_SCENE = ("2/4  Create a Jenkins API token", [
    ("note", "# In Jenkins (browser):"),
    ("note", "#   your user (top right)  ->  Security  ->  API Token  ->  Add new token"),
    ("note", "#   name it e.g. 'claude-mcp'  ->  Generate  ->  copy the token"),
    ("dim", ""),
    ("warn", "# Keep it secret: never commit it. Put it only in your MCP client config."),
])

CLONE_SCENES = [
    ("1/4  Install (Python 3.11+)", [
        ("cmd", "git clone https://github.com/GowthamReddy-E/Jenkins_mcp.git"),
        ("cmd", "cd Jenkins_mcp"),
        ("cmd", "python3.12 -m venv .venv"),
        ("cmd", ".venv/bin/pip install -e ."),
        ("ok", "Successfully installed jenkins-mcp-0.1.0"),
    ]),
    TOKEN_SCENE,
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

JSON_SCENES = [
    ("1/4  Install uv once (runs the server without cloning)", [
        ("cmd", "brew install uv"),
        ("dim", "# Linux / Windows: see https://docs.astral.sh/uv/getting-started/installation/"),
        ("cmd", "uvx --version"),
        ("ok", "uvx 0.14.0"),
    ]),
    TOKEN_SCENE,
    ("3/4  Paste this into your client's MCP config file", [
        ("note", "# Claude Desktop (macOS): ~/Library/Application Support/Claude/claude_desktop_config.json"),
        ("code", "{"),
        ("code", '  "mcpServers": {'),
        ("code", '    "jenkins": {'),
        ("code", '      "command": "uvx",'),
        ("code", '      "args": ["--from",'),
        ("code", '               "git+https://github.com/GowthamReddy-E/Jenkins_mcp.git@v0.3.0",'),
        ("code", '               "jenkins-mcp"],'),
        ("code", '      "env": {'),
        ("code", '        "JENKINS_URL": "https://jenkins.example.com",'),
        ("code", '        "JENKINS_USERNAME": "your-username",'),
        ("code", '        "JENKINS_API_TOKEN": "your-api-token",'),
        ("code", '        "JENKINS_READ_ONLY": "true"'),
        ("code", "      }"),
        ("code", "    }"),
        ("code", "  }"),
        ("code", "}"),
    ]),
    ("4/4  Restart the client and check", [
        ("note", "# Save, then fully quit and reopen the app (Claude Desktop: Cmd+Q)."),
        ("note", "# First start downloads the server (~25 s); later starts are instant."),
        ("note", "# The same JSON works in Cursor (~/.cursor/mcp.json) and Claude Code (.mcp.json):"),
        ("cmd", "claude mcp list"),
        ("ok", "jenkins: uvx --from git+.../Jenkins_mcp.git@v0.3.0 jenkins-mcp - ✔ Connected"),
        ("ask", "Why did the last build of team/api fail?"),
        ("tool", "● jenkins - analyze_build_failure (job: \"team/api\")"),
        ("cmd2", "Root cause: git fetch was rejected (\"Authentication failed\"); rotate the credential."),
    ]),
]

WRITE_SCENES = [
    ("1/4  Decide what to enable (read-only is the safe default)", [
        ("note", "# Without JENKINS_READ_ONLY=true, tools that CHANGE Jenkins are loaded too:"),
        ("note", "#   trigger / stop / rebuild, approve inputs, delete jobs, plugins, restart, ..."),
        ("warn", "# Precautions:"),
        ("warn", "#   - use a least-privilege Jenkins user (it can only do what that user can do)"),
        ("warn", "#   - load only what you need: JENKINS_TOOLSETS=insights,access = 2 change tools"),
        ("warn", "#   - never 'always allow' destructive tools; read each request before approving"),
        ("warn", "#   - keep production read-only; use write mode on a test instance or folder first"),
    ]),
    ("2/4  Register with write access (example: only RBAC group members)", [
        ("cmd", "claude mcp remove jenkins --scope user"),
        ("cmd", "claude mcp add jenkins --scope user \\"),
        ("cont", "    -e JENKINS_URL=https://jenkins.example.com \\"),
        ("cont", "    -e JENKINS_USERNAME=your-username \\"),
        ("cont", "    -e JENKINS_API_TOKEN=your-api-token \\"),
        ("cont", "    -e JENKINS_TOOLSETS=insights,access \\"),
        ("cont", '    -- "$(pwd)/.venv/bin/jenkins-mcp"'),
        ("dim", "# note: no JENKINS_READ_ONLY=true"),
        ("cmd", "claude mcp list"),
        ("ok", "jenkins: ~/Jenkins_mcp/.venv/bin/jenkins-mcp - ✔ Connected"),
    ]),
    ("3/4  Claude asks before it changes anything", [
        ("cmd", "claude"),
        ("ask", "Add user jdoe to the team-builders group in folder team"),
        ("tool", "● jenkins - add_group_member (group: \"team-builders\", member: \"jdoe\", folder: \"team\")"),
        ("warn", "  Allow this tool call?   1. Yes   2. No"),
        ("cmd2", "  > 1. Yes"),
        ("ok", "  ⎿  changed: true, roles_granted: [\"builder\"] (verified by re-reading the group)"),
        ("cmd2", "Added jdoe to team-builders; they now have the builder role in folder team."),
    ]),
    ("4/4  Check the audit log (and undo if needed)", [
        ("cmd", "tail -1 ~/.jenkins-mcp/audit.jsonl"),
        ("out", '{"ts": "2026-12-20T10:15:02+00:00", "tool": "add_group_member", "user": "your-username",'),
        ("out", ' "args": {"group": "team-builders", "member": "jdoe", "folder": "team"}, "outcome": "ok", ...}'),
        ("dim", ""),
        ("note", "# Undo: ask \"Remove jdoe from team-builders in folder team\" (remove_group_member)."),
        ("note", "# Back to safe mode: re-register with -e JENKINS_READ_ONLY=true"),
    ]),
]

LINUX_SCENES = [
    ("1/4  Install Python 3.11+, git and uv (Linux)", [
        ("cmd", "sudo apt install -y python3.12 python3.12-venv git"),
        ("dim", "# Fedora / RHEL: sudo dnf install -y python3.12 git    older distros: uv python install 3.12"),
        ("cmd", "curl -LsSf https://astral.sh/uv/install.sh | sh"),
        ("cmd", "uvx --version"),
        ("ok", "uvx 0.14.0"),
    ]),
    ("2/4  Option A: clone + claude mcp add", [
        ("cmd", "git clone https://github.com/GowthamReddy-E/Jenkins_mcp.git && cd Jenkins_mcp"),
        ("cmd", "python3.12 -m venv .venv && .venv/bin/pip install -e ."),
        ("cmd", "claude mcp add jenkins --scope user \\"),
        ("cont", "    -e JENKINS_URL=https://jenkins.example.com \\"),
        ("cont", "    -e JENKINS_USERNAME=your-username \\"),
        ("cont", "    -e JENKINS_API_TOKEN=your-api-token \\"),
        ("cont", "    -e JENKINS_READ_ONLY=true \\"),
        ("cont", '    -- "$(pwd)/.venv/bin/jenkins-mcp"'),
        ("out", "Added stdio MCP server jenkins to user config"),
    ]),
    ("3/4  Option B: JSON config, no clone (Cursor, Claude Code .mcp.json)", [
        ("note", "# Cursor: ~/.cursor/mcp.json        Claude Code: .mcp.json in your project"),
        ("code", "{"),
        ("code", '  "mcpServers": {'),
        ("code", '    "jenkins": {'),
        ("code", '      "command": "uvx",'),
        ("code", '      "args": ["--from",'),
        ("code", '               "git+https://github.com/GowthamReddy-E/Jenkins_mcp.git@v0.3.0",'),
        ("code", '               "jenkins-mcp"],'),
        ("code", '      "env": {'),
        ("code", '        "JENKINS_URL": "https://jenkins.example.com",'),
        ("code", '        "JENKINS_USERNAME": "your-username",'),
        ("code", '        "JENKINS_API_TOKEN": "your-api-token",'),
        ("code", '        "JENKINS_READ_ONLY": "true"'),
        ("code", "      }"),
        ("code", "    }"),
        ("code", "  }"),
        ("code", "}"),
    ]),
    ("4/4  Check it and ask a question", [
        ("cmd", "claude mcp list"),
        ("ok", "jenkins: ~/Jenkins_mcp/.venv/bin/jenkins-mcp - ✔ Connected"),
        ("note", "# Internal Jenkins with a company CA? Add it to the system trust store once:"),
        ("note", "#   sudo cp company-ca.crt /usr/local/share/ca-certificates/ && sudo update-ca-certificates"),
        ("ask", "Why did the last build of team/api fail?"),
        ("tool", "● jenkins - analyze_build_failure (job: \"team/api\")"),
    ]),
]

WINDOWS_SCENES = [
    ("1/4  Install Python 3.11+, git and uv (Windows, PowerShell)", [
        ("ps", "winget install -e --id Python.Python.3.12"),
        ("ps", "winget install -e --id Git.Git"),
        ("ps", "winget install -e --id astral-sh.uv"),
        ("dim", "# open a new PowerShell window so the new commands are on PATH"),
        ("ps", "py -3.12 --version"),
        ("ok", "Python 3.12.10"),
    ]),
    ("2/4  Option A: clone + claude mcp add", [
        ("ps", "git clone https://github.com/GowthamReddy-E/Jenkins_mcp.git; cd Jenkins_mcp"),
        ("ps", "py -3.12 -m venv .venv; .venv\\Scripts\\pip install -e ."),
        ("ps", "claude mcp add jenkins --scope user `"),
        ("cont", "    -e JENKINS_URL=https://jenkins.example.com `"),
        ("cont", "    -e JENKINS_USERNAME=your-username `"),
        ("cont", "    -e JENKINS_API_TOKEN=your-api-token `"),
        ("cont", "    -e JENKINS_READ_ONLY=true `"),
        ("cont", '    -- "$PWD\\.venv\\Scripts\\jenkins-mcp.exe"'),
        ("out", "Added stdio MCP server jenkins to user config"),
    ]),
    ("3/4  Option B: JSON config, no clone (Claude Desktop, Cursor)", [
        ("note", "# Claude Desktop: %APPDATA%\\Claude\\claude_desktop_config.json"),
        ("note", "# Cursor: %USERPROFILE%\\.cursor\\mcp.json"),
        ("code", "{"),
        ("code", '  "mcpServers": {'),
        ("code", '    "jenkins": {'),
        ("code", '      "command": "uvx",'),
        ("code", '      "args": ["--from",'),
        ("code", '               "git+https://github.com/GowthamReddy-E/Jenkins_mcp.git@v0.3.0",'),
        ("code", '               "jenkins-mcp"],'),
        ("code", '      "env": {'),
        ("code", '        "JENKINS_URL": "https://jenkins.example.com",'),
        ("code", '        "JENKINS_USERNAME": "your-username",'),
        ("code", '        "JENKINS_API_TOKEN": "your-api-token",'),
        ("code", '        "JENKINS_READ_ONLY": "true"'),
        ("code", "      }"),
        ("code", "    }"),
        ("code", "  }"),
        ("code", "}"),
    ]),
    ("4/4  Restart the app, check it and ask", [
        ("note", "# Fully quit the app (tray icon -> Quit) and start it again."),
        ("note", "# App can't find uvx? Run  where.exe uvx  and put that full path in \"command\" (use \\\\ in JSON)."),
        ("ps", "claude mcp list"),
        ("ok", "jenkins: ...\\.venv\\Scripts\\jenkins-mcp.exe - ✔ Connected"),
        ("note", "# Audit log of changes: %USERPROFILE%\\.jenkins-mcp\\audit.jsonl"),
        ("ask", "Why did the last build of team/api fail?"),
        ("tool", "● jenkins - analyze_build_failure (job: \"team/api\")"),
    ]),
]

# file stem -> (window title, scenes)
DEMOS = {
    "setup-clone-cli": ("Jenkins MCP: clone + claude mcp add", CLONE_SCENES),
    "setup-json-config": ("Jenkins MCP: JSON config, no clone (uvx)", JSON_SCENES),
    "setup-write-access": ("Jenkins MCP: turning on write access (without read-only)", WRITE_SCENES),
    "setup-linux": ("Jenkins MCP on Linux", LINUX_SCENES),
    "setup-windows": ("Jenkins MCP on Windows (PowerShell)", WINDOWS_SCENES),
}


TYPED = ("cmd", "ask", "cont", "ps")
PROMPTS = {"cmd": "$ ", "ask": "> ", "ps": "PS> "}


def timeline(scenes: list) -> tuple[list[dict], float]:
    """Compute start/end times of every line and scene."""
    items, t = [], 0.6
    for si, (title, lines) in enumerate(scenes):
        scene_start, y = t, TOP
        scene_items = [{"kind": "title", "text": title, "scene": si, "y": H - 22,
                        "start": scene_start, "type_end": scene_start}]
        for kind, text in lines:
            typed = kind in TYPED
            start = t + (0.25 if typed else CODE_GAP if kind == "code" else OUT_GAP)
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
    prefix = PROMPTS.get(kind, "")
    color = COLORS.get({"cont": "cmd", "ask": "cmd", "cmd2": "cmd", "ps": "cmd"}.get(kind, kind), COLORS["cmd"])
    parts = []
    if prefix:
        pc = COLORS["prompt"] if kind in ("cmd", "ps") else COLORS["tool"]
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


def build(demo: str, at: float | None = None) -> str:
    window_title, scenes = DEMOS[demo]
    items, total = timeline(scenes)
    defs, bodies, css = [], [], []

    def p(seconds: float) -> str:  # time -> keyframe percentage of the loop
        return f"{100 * seconds / total:.3f}%"

    for i, it in enumerate(items):
        d, b = line_svg(it, i)
        typed = it["kind"] in TYPED
        prefix_chars = len(PROMPTS.get(it["kind"], ""))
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
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Animated walkthrough: {escape(window_title)}">
<title>{escape(window_title)}: {escape(" / ".join(t for t, _ in scenes))}</title>
<style>{style}</style>
<defs>{"".join(defs)}</defs>
<rect width="{W}" height="{H}" rx="10" fill="#0d1117"/>
<rect width="{W}" height="36" rx="10" fill="#161b22"/><rect y="26" width="{W}" height="10" fill="#161b22"/>
<circle cx="22" cy="18" r="6" fill="#ff5f57"/><circle cx="42" cy="18" r="6" fill="#febc2e"/><circle cx="62" cy="18" r="6" fill="#28c840"/>
<text x="{W / 2}" y="23" text-anchor="middle" class="t" fill="#8b949e" style="font-size:13px">{escape(window_title)}</text>
<rect x="0" y="{H - 44}" width="{W}" height="44" fill="#161b22"/><rect x="0" y="{H - 44}" width="{W}" height="1" fill="#30363d"/>
{chr(10).join(bodies)}
</svg>
"""


def out_path(demo: str) -> Path:
    return Path(__file__).with_name(f"{demo}.svg")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", choices=list(DEMOS), help="only this demo (default: all)")
    ap.add_argument("--at", type=float, help="write a static frame at this time (seconds)")
    ap.add_argument("-o", "--out", help="output file (with --demo)")
    a = ap.parse_args()
    for demo in [a.demo] if a.demo else DEMOS:
        out = Path(a.out) if a.out and a.demo else out_path(demo)
        out.write_text(build(demo, a.at), encoding="utf-8")
        _, total = timeline(DEMOS[demo][1])
        print(f"wrote {out} ({out.stat().st_size} bytes, loop {total:.1f}s)")
