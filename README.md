# DVP Copilot

An engineer asks for a durability check in plain English. DVP Copilot finds the matching DVP clause, sets up the
load case through typed, tested tools, checks the model, solves it in CalculiX and reports PASS or FAIL against the
clause. It asks the engineer when information is missing. **The LLM plans; it never writes the solver deck.**
It runs on a local model through Ollama, with no API key.

![DVP Copilot demo app: an agent runs CalculiX checks from plain-English requests, with a 3D results viewer and a step-by-step chat](docs/img/demo_web.gif)

*2 min 49 s, recorded from the demo app in Live mode: each request is typed in plain English, the local model
(qwen3:8b on Ollama) plans every step, and the tools and CalculiX solves are real. The model's waits are fast-forwarded
and labelled with the real time. [Full-quality MP4](docs/img/demo_web.mp4). It shows a pass, the 3D
post-processing, a fail and its fix, a missing input and an out-of-scope refusal.*

The earlier test-UI video, with the local model running live: [demo.mp4](docs/img/demo.mp4). How both are made:
[tools/demo](tools/demo/README.md).

## Why
Setting up durability load cases from a DVP sheet is slow and error-prone: the right clause, loads, constraints,
units and material all have to be found and typed correctly. An LLM is good at reading a request and planning the
steps, but unsafe at writing a solver deck. So here the LLM only picks tools and arguments; deterministic code
builds the deck, checks it and judges the result.

## How it works
![Architecture: the LLM plans; guardrails, checks, the solver and the verdict are deterministic code](docs/img/architecture.svg)

- **Tools the agent can call:** `search_dvp` (BM25 over the clauses), `get_clause`, `load_model`,
  `apply_load_case` (only the clause's loads and constraints; the agent can add the inputs the clause asks for,
  and tube or material changes the engineer asked for), `run_checks`, `solve`, `surrogate_estimate`,
  `ask_engineer`.
- **Five checks before a result is trusted:** units in plausible ranges, the model restrained in all six
  rigid-body modes, no free nodes, mass within 2% of the model card, and reactions balancing the applied load
  within 0.5%.
- **Guard rails in code, not in the prompt:** engineer inputs are parsed and range-checked ("5", "5 kg",
  "the rated luggage mass is 5 kg"), and requests for analyses no clause covers (fatigue life, modal, buckling,
  thermal, crash) are refused without a verdict.
- **Plans checked against the engineer's words:** before anything is staged, the clause must match the request,
  every engineer input must be a mass the engineer gave, stated loads that conflict with the clause and requested
  tube or material changes missing from the plan block the solve, and the agent has to ask
  ([what it changed](#with-guardrails-m5)).
- **Surrogate to explore, solver to decide:** for "what if" questions over tube wall thicknesses the agent can
  screen candidates with a Gaussian process fitted on 360 of the pipeline's own CalculiX solves (leave-one-out
  R² 0.992 to 1.000; on 90 fresh solves, mean error 0.1 to 1.3% and the same side of the limit every time, with
  calibrated bands holding 94% of them). It gives an estimate, a band and a trust grade, never a verdict; the
  chosen design is always solved. This is the split used in the author's
  frame weight-optimisation work, in miniature; see also the
  [mesh-to-stress GNN surrogate](https://github.com/AlfredChettiar/mesh-stress-surrogate).
- **Outputs:** every solve writes the CalculiX deck and ASCII results, plus a HyperMesh/HyperView pair: a complete
  SOL 101 `.bdf` (loads and constraints included) and `.hwascii` results.
- **Checked against:** beam theory (cantilever tip deflection to 5 figures), an independent Python stiffness
  solve, and OptiStruct (steering head displacement 9.021688 mm against CalculiX's 9.021679 mm).

## Results
52 requests ([bench/requests.yaml](bench/requests.yaml)): direct, paraphrased, modified (tube or material change),
missing information (must ask) and traps (wrong units, loads that conflict with the clause, no such clause, fatigue
and similar questions). Graded in code, no LLM judge: *success* is the right load case solved with the right verdict,
or asking or refusing when it should; *wrong load case* is a verdict on the wrong problem, the safety number. The
right verdicts come from solving the expected load case, not from hand-typed answers. Raw results:
[bench/results](bench/results). One run per cell.

| Arm | Model | Retrieval | Date | Success | Wrong load case | Ask recall | Ask precision | Tool calls | s / request |
|---|---|---|---|---|---|---|---|---|---|
| Claude Code | claude-sonnet-5-5 | off | 2026-12-12 | 51/52 | 1 | 0.941 | 1.0 | 3.5 | 13.7 |
| Claude Code | claude-sonnet-5-5 | on | 2026-12-12 | 51/52 | 1 | 0.941 | 1.0 | 3.6 | 14.4 |
| local (Ollama) | qwen3:8b | off | 2026-12-12 | 43/52 | 4 | 0.765 | 0.722 | 4.1 | 209.3 |
| local (Ollama) | qwen3:8b | on | 2026-12-12 | 42/52 | 7 | 0.647 | 0.786 | 4.8 | 199.9 |

Local model on a laptop CPU (AMD Ryzen AI 5 340, no GPU); Claude Code headless on a Claude plan, using the same tools
over MCP. The local retrieval-off times include a stretch where a duplicate run shared the CPU.

**Where it fails.** The costly failures are verdicts on the wrong problem, and nearly all come from solving when
the agent should have asked: the local model ran a default clause for vague requests ("Does the frame pass?"), ran
DVP-FR-01 as written when asked for a 120 kg rider, ran a check unchanged when told to change a tube without a size,
and once invented a 15 kg luggage mass. Claude's only miss, in both settings, was converting "98 N" of luggage to
9.99 kg itself and solving, instead of asking about the unit (the code's input check never saw the newtons). The local
model also asks when it does not need to (5 requests that gave everything, such as "22 lb"), and with retrieval on it
once picked the cornering clause for an emergency stop. Retrieval made no difference for Claude and a small one, in
both directions, for qwen3:8b; with six clauses, listing them all works as well as searching.

### With guardrails (M5)
Code now checks every plan against the engineer's words before solving: the clause must be named or match the
request, inputs must be masses the engineer gave, stated loads that conflict with the clause and requested changes
missing from the plan block the solve, and the agent asks instead ([details](docs/progress/M5.md)).

| Arm | Retrieval | Success before → after | Wrong load case before → after |
|---|---|---|---|
| Claude Code | on | 51 → 52 | 1 → **0** |
| Claude Code | off | 51 → 52 | 1 → **0** |
| local qwen3:8b | on | 42 → 47 | 7 → **0** |
| local qwen3:8b | off | 43 → 45 | 4 → **1** (a guardrail bug, since fixed and rechecked) |

On 12 held-out requests written after the guardrails, the local model's wrong load cases went from 6 to 3; Claude
had none either way. The three left are known gaps: a request naming two checks at once, an acceleration the clause
has in a different direction, and a force in kgf.

## Status
v1.1.0: milestones M0 to M6 are built, tested and signed off, including the demo web app shown above. M7, Claude mode
in that app, is built and waiting for its manual check. See the [plan](docs/PLAN.md), the
[progress log](docs/progress/README.md) and the [manual checks](manual_verification/README.md).

## Limits
A beam model of a generic frame, linear static load cases only, six synthetic DVP clauses, a small local model on
a CPU (2 to 4 minutes a request), and a benchmark of one run per cell on 52 requests written by the author. All DVP clauses and
numbers in this repo are synthetic. The guardrails are pattern checks on the request text, not
understanding: they miss the three held-out cases above, and anything phrased in ways they do not look for. The
surrogate covers wall thicknesses from 0.7x to 1.4x the model card with the outer diameters fixed; outside that it
says so and the agent must solve. The benchmark was run before the surrogate tool was added. A verdict without a solve is sent back to the
local model once and then marked "No verdict"; in Claude mode it is only marked, and the small model can still quote numbers no tool gave it.

## Run it (Windows)
1. **CalculiX:** install [PrePoMax](https://prepomax.fs.um.si/) (it ships `ccx`) under Downloads or Program Files,
   or set `CCX_PATH` to a `ccx` executable, or put `ccx` on PATH (Linux: `apt install calculix-ccx`).
2. **Ollama:** install [Ollama](https://ollama.com/), then `ollama pull qwen3:8b`.
3. **Python 3.11+:**
   ```powershell
   python -m venv .venv
   .venv\Scripts\pip install -e .[dev]
   ```
4. **The demo app:** `.venv\Scripts\python -m dvp_copilot.web` opens http://localhost:8600: a 3D results viewer
   (contours, deformed shape, hotspots, probe) next to the agent's live steps and a results summary. Replay mode
   plays the example requests with real tools and solves and needs no Ollama; Live mode runs qwen3:8b; Claude mode plans
   with Claude Code on your own login (install it, run `claude`, `/login`), with no API key. It uses the
   latest Sonnet; set `DVP_CLAUDE_MODEL=opus` for Opus. The older
   test page is still there: `.venv\Scripts\streamlit run app\streamlit_app.py` (http://localhost:8501).

From the command line:
```powershell
.venv\Scripts\dvp-copilot ask "Will the frame survive hard cornering?"
.venv\Scripts\dvp-copilot batch bench\m2_requests.yaml
.venv\Scripts\python -m dvp_copilot.run_clause DVP-FR-05 --gauge top=38x3.2   # no LLM
.venv\Scripts\dvp-copilot surrogate-r2        # surrogate fit quality; surrogate-sample refits it
.venv\Scripts\dvp-copilot bench --arm local --only B05,B31   # benchmark requests; --arm claude needs the claude CLI
.venv\Scripts\python -m pytest
```
Each solve writes `runs/<run id>/<clause>.inp`, `.frd` and `.dat` (CalculiX ASCII), `.bdf` and `.hwascii`. In
HyperView, load the `.bdf` as the model and the `.hwascii` as the results.

## Later
Shell frame model, PSD fatigue, the GNN stress-field surrogate as a pre-screen (different geometry type, so not
in v1.0), surrogate features for outer diameters and materials, checks for the three known guardrail gaps, and an
asynchronous report mode.
