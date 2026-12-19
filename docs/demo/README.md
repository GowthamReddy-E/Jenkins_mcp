# Setup demos

The animated walkthroughs in the main README are generated, not recorded:

| File | Shows |
|------|-------|
| `setup-clone-cli.svg` | Option A: clone, install, create token, `claude mcp add`, ask a question |
| `setup-json-config.svg` | Option B: install uv, create token, paste the JSON config (`uvx`), restart and check |
| `setup-linux.svg` | Linux: apt/dnf + uv install, Option A, Option B (Cursor / `.mcp.json`), company CA tip |
| `setup-windows.svg` | Windows PowerShell: winget installs, Option A (`.venv\Scripts`, backticks), Option B (Claude Desktop / Cursor paths), `where.exe uvx` tip |
| `setup-write-access.svg` | Turning on write access: precautions, register without read-only, approval prompt, audit log, undo |

```bash
python docs/demo/make_setup_demo.py     # regenerate all demos after editing the scenes
python docs/demo/make_setup_demo.py --demo setup-json-config --at 20 -o /tmp/frame.svg  # static frame
```

`tests/test_demo.py` fails if an SVG is out of date with the script, or if the JSON demo's
`@vX.Y.Z` tag doesn't match the package version (update it when releasing). Commit both together.
It uses placeholder values only (`jenkins.example.com`, `your-api-token`): never put real
hostnames, job names or tokens in it.

Want a real screen recording too? Record with QuickTime (File → New Screen Recording), then open
`README.md` on github.com → edit → drag the `.mp4` into the editor. GitHub uploads it and inserts a
link that plays inline. Don't commit video files to the repo: GitHub won't play them inline.
