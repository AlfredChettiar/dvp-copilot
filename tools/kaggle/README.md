# Local-model benchmark on a Kaggle GPU

`m4_local_gpu.ipynb` runs the M4 local-model arm (Ollama `qwen3:8b`, retrieval on and off) on a free Kaggle T4,
so it runs in parallel with the laptop and much faster than CPU (about 3 to 4 minutes per request on the laptop).

It reuses `dvp-copilot bench --arm local` as is: same requests, same grader, same JSON format. Nothing is forked.

## Run it
1. kaggle.com > Create > New Notebook > File > Import Notebook > upload `m4_local_gpu.ipynb`.
2. Right panel, Settings: Accelerator **GPU T4**, Internet **on** (Internet needs a phone-verified account).
3. Run All. For a quick check first, set `ONLY = "B05,B31,B44"` in the first code cell.
4. When it ends, Output tab: download `kaggle_results.zip`, `environment.json` and `solver_runs.zip`.
   Results go in the repo under `bench/results/kaggle/` (kept apart so `bench-table` still shows the laptop runs).

No secret is needed: the repo is public and nothing is pushed back. If you would rather push it with the Kaggle CLI,
keep the token in your local `~/.kaggle/kaggle.json`, never in the notebook or a chat.

## What differs from the laptop
| | Laptop | Kaggle |
|---|---|---|
| Model runs on | CPU | NVIDIA T4 GPU (cell checks `ollama ps` says 100% GPU) |
| CalculiX | PrePoMax `ccx_dynamic.exe` (Windows) | Linux `ccx` from apt, or conda-forge when apt is too old |
| OS / Python | Windows | Kaggle's Linux image, own venv |

All of it is written to `environment.json`. CalculiX must be 2.21 or newer: 2.17 (Ubuntu 22.04's apt package)
runs, but gives wrong U1 beam results; the notebook's `pytest` gate (`DVP_REQUIRE_CCX=1`) catches that.
Ollama runs at temperature 0, but GPU and CPU arithmetic differ slightly, so a few requests may take a different
path. Compare the rates, not request by request, and expect seconds per request to be much lower.
