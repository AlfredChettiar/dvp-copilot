"""Static copy of the demo web app for a website: ``python -m dvp_copilot.export_demo <site>/demo``.
The site must serve the folder from its root, under the same name.

Runs every replay example with the real tools and CalculiX, records the events the server would stream, and writes
the page, the viewer and ``recorded.json``. The result needs no server, solver or model: ``app/web/recorded.js``
answers the app's API calls from the recording."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

from .backends.ollama import DEFAULT_MODEL
from .plot import model_data
from .surrogate import estimate
from .web import DEMOS, WEB, App, guide

# (text in app/web/index.html, what the static page has instead)
EDITS = [
    ("<title>DVP Copilot</title>",
     ('<title>Try DVP Copilot | Alfred Chettiar</title>\n<meta name="description" content="Recorded runs of DVP Copilot: '
     'an LLM agent plans a durability check, CalculiX solves it, and the result opens in a 3D viewer.">')),
    ('"/static/vendor/three.module.min.js"}',
     ('"./vendor/three.module.min.js",\n "/static/vendor/OrbitControls.js": "./vendor/OrbitControls.js",\n '
     '"/static/vendor/RoomEnvironment.js": "./vendor/RoomEnvironment.js"}')),
    ("<body>", '<body class="recorded">'),
    (("<p>Ask for a durability check in plain English. An LLM plans the work; tested tools build the CalculiX "
     "deck, check it, solve it and judge it against the design verification plan.</p>"),
     ("<p>Recorded runs. The tools, checks and CalculiX results are real; the model's plan is scripted from live "
     "runs and its thinking time is shortened.</p>")),
    ('<div class="top-actions">',
     '<div class="top-actions">\n  <a class="guide-btn" href="../#copilot">Back to portfolio</a>'),
    ('<details class="examples" id="examples">', '<details class="examples" id="examples" open>'),
    ("Five ready-made requests that show what the agent does", "Click one to play it"),
    ("<h2>Type a request, or open Example requests above</h2>", "<h2>Pick an example request above</h2>"),
    ("Open Example requests above. Switch to Live or Claude to type your own request.", "Pick an example request above."),
    ('href="/static/', 'href="'),
    ('<script type="module" src="/static/app.js">', '<script src="recorded.js"></script>\n<script type="module" src="app.js">'),
]  # fmt: skip


def record(out_dir: Path) -> dict[str, list]:
    """demo -> for each message, its events as [seconds since the message was sent, event]."""
    estimate("DVP-FR-05")  # fit the surrogates first: the one-time fit takes about 30 s and would be replayed
    app, runs = App(out_dir), {}
    for demo, d in DEMOS.items():
        app.reset("replay", demo)
        runs[demo] = []
        for text in d["messages"]:
            events: list = []
            t0 = time.perf_counter()
            app.send(text, lambda e, t0=t0, events=events: events.append([round(time.perf_counter() - t0, 2), e]))
            runs[demo].append(events)
    return runs


def export(folder: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        demos = {k: {x: d[x] for x in ("label", "about", "messages")} for k, d in DEMOS.items()}
        data = {"info": {"model": DEFAULT_MODEL, "problem": None, "demos": demos, "guide": guide(),
                         "frame": model_data()}, "runs": record(Path(tmp))}  # fmt: skip
        # the results name their files: keep the names, drop this machine's folder
        text = json.dumps(data, default=str, separators=(",", ":")).replace(json.dumps(tmp)[1:-1], "runs")
    text = text.replace("behaviour", "behavior").replace("kerb", "curb")  # the site uses American spelling
    html = (WEB / "index.html").read_text(encoding="utf-8")
    # some hosts serve /demo without the final slash, which would break the page's relative paths
    html = html.replace('<meta charset="utf-8">', f'<meta charset="utf-8">\n<base href="/{folder.name}/">')
    for old, new in EDITS:
        if html.count(old) != 1:
            raise ValueError(f"app/web/index.html changed: expected exactly one {old!r}")
        html = html.replace(old, new)
    shutil.copytree(WEB, folder, dirs_exist_ok=True)
    (folder / "index.html").write_text(html, encoding="utf-8")
    (folder / "recorded.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    export(Path(sys.argv[1]))
