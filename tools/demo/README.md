# Demo videos

How `docs/img/demo_web.mp4` and `docs/img/demo.mp4` (and their GIFs) are made. `videokit.py` is the shared
renderer (cursor, clicks, spotlights, zooms, captions, chapter cards). Nothing here is part of the app.

## Streamlit test UI (`demo.mp4`)

1. Start Ollama and the app: `streamlit run app/streamlit_app.py --server.port 8502`.
2. `python tools/demo/capture.py http://localhost:8502 <cap-folder>` drives the page with Playwright and saves a
   screenshot plus the position of each panel, button, table and plot at every step (about 15 minutes of model time).
3. `FFMPEG=<path to ffmpeg.exe> python tools/demo/editor.py <cap-folder> docs/img/demo.mp4` turns them into the
   edited video: cursor moves and clicks, highlight boxes, zooms, captions and chapter cards. Model waits are
   time-lapsed and labelled with the real time. Add `--preview` to write stills only.
4. GIF: `ffmpeg -i docs/img/demo.mp4 -vf "fps=8,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle" docs/img/demo.gif`

## Demo web app (`demo_web.mp4`)

1. Start the app in Replay mode with a slower pace, so each step is readable:
   `DVP_NO_BROWSER=1 DVP_REPLAY_PAUSE=2.5 python -m dvp_copilot.web` (port 8600). The model turns are scripted;
   the tools and CalculiX solves are real.
2. `python tools/demo/capture_web.py http://localhost:8600 <cap-folder>` runs the five examples, the guide and the
   viewer tools (probe, orbit, contours, threshold, animate, views) and saves each state. Set `CHROMIUM` to use a
   browser other than Playwright's own.
3. `python tools/demo/web_editor.py <cap-folder> docs/img/demo_web.mp4` edits it (`--preview` for stills only).
   `DEMO_FONTS` can point at a folder with the IBM Plex Sans TTFs.
4. GIF: the command above with `fps=6` and `demo_web`.
