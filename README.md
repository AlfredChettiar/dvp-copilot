# DVP Copilot

An engineer asks for a durability check in plain English. DVP Copilot finds the matching DVP clause, sets up the
load case through typed, tested tools, checks the model, solves it in CalculiX and reports PASS or FAIL against the
clause. It asks the engineer when information is missing. **The LLM plans; it never writes the solver deck.**
It runs on a local model through Ollama, with no API key.

![DVP Copilot demo: asks for a missing input, rejects a bad answer, fails a stiffness check, passes with a thicker tube, refuses a fatigue question](docs/img/demo.gif)

*88 s, recorded from the running app: [full-quality MP4](docs/img/demo.mp4). The waits for the local model (1 to 4
minutes a request on a laptop CPU) are time-lapsed and labelled with the real time. How it is made:
[tools/demo](tools/demo/README.md).*

## Why
Setting up durability load cases from a DVP sheet is slow and error-prone: the right clause, loads, constraints,
units and material all have to be found and typed correctly. An LLM is good at reading a request and planning the
steps, but unsafe at writing a solver deck. So here the LLM only picks tools and arguments; deterministic code
builds the deck, checks it and judges the result.

## How it works
- **Tools the agent can call:** `search_dvp` (BM25 over the clauses), `get_clause`, `load_model`,
  `apply_load_case` (only the clause's loads and constraints; the agent can add the inputs the clause asks for,
  and tube or material changes the engineer asked for), `run_checks`, `solve`, `ask_engineer`.
- **Five checks before a result is trusted:** units in plausible ranges, the model restrained in all six
  rigid-body modes, no free nodes, mass within 2% of the model card, and reactions balancing the applied load
  within 0.5%.
- **Guard rails in code, not in the prompt:** engineer inputs are parsed and range-checked ("5", "5 kg",
  "the rated luggage mass is 5 kg"), and requests for analyses no clause covers (fatigue life, modal, buckling,
  thermal, crash) are refused without a verdict.
- **Outputs:** every solve writes the CalculiX deck and ASCII results, plus a HyperMesh/HyperView pair: a complete
  SOL 101 `.bdf` (loads and constraints included) and `.hwascii` results.
- **Checked against:** beam theory (cantilever tip deflection to 5 figures), an independent Python stiffness
  solve, and OptiStruct (steering head displacement 9.021688 mm against CalculiX's 9.021679 mm).

## Status
M0 to M2 are done and signed off; M3 (this demo page) is in review. **No benchmark results are claimed yet**; the
benchmark comes in M4. On the 10 M2 development requests, qwen3:8b chose the right clause and verdict, or asked or
refused correctly, in 10 of 10 (those requests were also used for tuning). See the [plan](docs/PLAN.md), the
[progress log](docs/progress/README.md) and the [manual checks](manual_verification/README.md).

## Limits
A beam model of a generic frame, linear static load cases only, six synthetic DVP clauses, a small local model on
a CPU (0.5 to 3 minutes a request, longer as a conversation grows), and no benchmark yet. All DVP clauses and
numbers in this repo are synthetic.

## Run it (Windows)
1. **CalculiX:** install [PrePoMax](https://prepomax.fs.um.si/) (it ships `ccx`) under Downloads or Program Files,
   or set `CCX_PATH` to a `ccx` executable, or put `ccx` on PATH (Linux: `apt install calculix-ccx`).
2. **Ollama:** install [Ollama](https://ollama.com/), then `ollama pull qwen3:8b`.
3. **Python 3.11+:**
   ```powershell
   python -m venv .venv
   .venv\Scripts\pip install -e .[dev]
   ```
4. **The demo page:** `.venv\Scripts\streamlit run app\streamlit_app.py`, then open http://localhost:8501 and try
   the example buttons in the sidebar.

From the command line:
```powershell
.venv\Scripts\dvp-copilot ask "Will the frame survive hard cornering?"
.venv\Scripts\dvp-copilot batch bench\m2_requests.yaml
.venv\Scripts\python -m dvp_copilot.run_clause DVP-FR-05 --gauge top=38x3.2   # no LLM
.venv\Scripts\python -m pytest
```
Each solve writes `runs/<run id>/<clause>.inp`, `.frd` and `.dat` (CalculiX ASCII), `.bdf` and `.hwascii`. In
HyperView, load the `.bdf` as the model and the `.hwascii` as the results.

## Later
Shell frame model, PSD fatigue, a GNN surrogate pre-screen, an asynchronous report mode.
