# DVP Copilot

An engineer asks for a durability check in plain English; DVP Copilot finds the matching DVP clause, sets up the
load case through typed, tested tools, checks the model, solves it in CalculiX and reports pass or fail against the
clause, asking the engineer when information is missing. **The LLM plans; it never writes the solver deck.**

## Status
Work in progress. M0 (solver in CI) and M1 (tools without an LLM) are built; the agent (M2) is next. No benchmark
results are claimed yet. See [docs/PLAN.md](docs/PLAN.md).

```
python -m dvp_copilot.run_clause DVP-FR-01
python -m dvp_copilot.run_clause DVP-FR-04 --param rated_luggage_mass=10
python -m dvp_copilot.run_clause DVP-FR-05 --gauge top=38x3.2
```
Each run writes `runs/<run id>/<clause>.inp`, `.frd` and `.dat`. In the `.frd`, the beam `S` block holds section
forces (N, moments, shears, torque), not stresses; von Mises is recovered in `results.py`.

All DVP clauses and numbers in this repo are synthetic. Solver results are written as ASCII `.frd` and `.dat`
so they open in HyperView, PrePoMax or cgx.

## Run the tests
```
python -m venv .venv
.venv/Scripts/pip install -e .[dev]          # Linux/macOS: .venv/bin/pip
set CCX_PATH=C:\path\to\ccx.exe              # or put ccx on PATH (apt install calculix-ccx)
pytest
```
