# Demo video

How `docs/img/demo.mp4` (and the README GIF) is made. Nothing here is part of the app.

1. Start Ollama and the app: `streamlit run app/streamlit_app.py --server.port 8502`.
2. `python tools/demo/capture.py http://localhost:8502 <cap-folder>` drives the page with Playwright and saves a
   screenshot plus the position of each panel, button, table and plot at every step (about 15 minutes of model time).
3. `FFMPEG=<path to ffmpeg.exe> python tools/demo/editor.py <cap-folder> docs/img/demo.mp4` turns them into the
   edited video: cursor moves and clicks, highlight boxes, zooms, captions and chapter cards. Model waits are
   time-lapsed and labelled with the real time. Add `--preview` to write stills only.
4. GIF: `ffmpeg -i docs/img/demo.mp4 -vf "fps=8,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle" docs/img/demo.gif`
