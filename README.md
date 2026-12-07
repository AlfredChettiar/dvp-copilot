# DVP Copilot

An engineer asks for a durability check in plain English; DVP Copilot finds the matching DVP clause, sets up the
load case through typed, tested tools, checks the model, solves it in CalculiX and reports pass or fail against the
clause, asking the engineer when information is missing. **The LLM plans; it never writes the solver deck.**

## Status
Work in progress (milestone M0: repo and solver). No benchmark results are claimed yet. See [docs/PLAN.md](docs/PLAN.md).

All DVP clauses and numbers in this repo are synthetic. Solver results are written as ASCII `.frd` and `.dat`
so they open in HyperView, PrePoMax or cgx.

## Run the tests
```
python -m venv .venv
.venv/Scripts/pip install -e .[dev]          # Linux/macOS: .venv/bin/pip
set CCX_PATH=C:\path\to\ccx.exe              # or put ccx on PATH (apt install calculix-ccx)
pytest
```
