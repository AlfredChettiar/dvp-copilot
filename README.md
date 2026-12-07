# DVP Copilot

An engineer asks for a durability check in plain English; DVP Copilot finds the matching DVP clause, sets up the
load case through typed, tested tools, checks the model, solves it in CalculiX and reports pass or fail against the
clause, asking the engineer when information is missing. **The LLM plans; it never writes the solver deck.**

## Status
Work in progress. M0 (solver in CI) and M1 (tools without an LLM) are done; M2 (the agent on a local model, qwen3:8b through Ollama) is built and in review. No benchmark
results are claimed yet. See [docs/PLAN.md](docs/PLAN.md), the per-milestone
[progress log](docs/progress/README.md) and the [manual verification checklists](manual_verification/README.md).

```
python -m dvp_copilot.run_clause DVP-FR-01
python -m dvp_copilot.run_clause DVP-FR-04 --param rated_luggage_mass=10
python -m dvp_copilot.run_clause DVP-FR-05 --gauge top=38x3.2
```
Each run writes `runs/<run id>/<clause>.inp` (CalculiX deck), `.frd`/`.dat` (CalculiX ASCII results) and a HyperView
pair: `<clause>.bdf` (Nastran model, same node and element ids) and `<clause>.hwascii` (Altair ASCII results:
displacement and rotation vectors; per-beam von Mises, axial force, bending moment and torque). In HyperView,
load the `.bdf` as the model and the `.hwascii` as the result file. In the `.frd`, the beam `S` block holds section
forces, not stresses; von Mises is recovered in `results.py`.

All DVP clauses and numbers in this repo are synthetic.

## Run the tests
```
python -m venv .venv
.venv/Scripts/pip install -e .[dev]          # Linux/macOS: .venv/bin/pip
set CCX_PATH=C:\path\to\ccx.exe              # or put ccx on PATH (apt install calculix-ccx)
pytest
```
