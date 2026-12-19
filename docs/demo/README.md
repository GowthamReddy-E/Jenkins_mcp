# Setup demo

`setup-demo.svg` is the animated walkthrough shown in the main README. It's generated, not recorded:

```bash
python docs/demo/make_setup_demo.py              # regenerate setup-demo.svg after editing SCENES
python docs/demo/make_setup_demo.py --at 25 -o /tmp/frame.svg   # static frame, to check layout
```

`tests/test_demo.py` fails if the SVG is out of date with the script, so commit both together.
It uses placeholder values only (`jenkins.example.com`, `your-api-token`): never put real
hostnames, job names or tokens in it.

Want a real screen recording too? Record with QuickTime (File → New Screen Recording), then open
`README.md` on github.com → edit → drag the `.mp4` into the editor. GitHub uploads it and inserts a
link that plays inline. Don't commit video files to the repo: GitHub won't play them inline.
