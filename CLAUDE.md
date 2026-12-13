# CLAUDE.md

Working rules for Claude Code, the AI coding assistant used to build this repository. People can read
the [README](README.md) and the [design doc](docs/PLAN.md) instead.

DVP Copilot: an engineer asks for a durability check in plain English; the agent finds the DVP clause, sets up the
load case through typed, tested tools, checks the model, solves it in CalculiX and reports PASS/FAIL against the clause.

## Rules
- **The LLM plans; it never writes the solver deck.** Decks come only from `deck_builder.py` and its templates,
  driven by typed `LoadCaseSpec` inputs.
- **No API key anywhere.** The LLM runs through Ollama (local) or Claude Code headless via MCP.
- **No proprietary data.** No company names, numbers, drawings or templates. All DVP clauses are synthetic and
  say so (`synthetic: true`); material values are handbook-typical with a cited source.
- Unit system everywhere inside the model: N, mm, tonne, s; stress in MPa. Convert at the boundary in `units.py`.
- Every solve also writes a HyperView pair: `<clause>.bdf` (complete SOL 101 deck with SPC1/FORCE, opens in
  HyperMesh, runs in OptiStruct) and `<clause>.hwascii` (Altair ASCII
  results), from `hyperview.py`. HyperView does not read `.frd`. Tests check both, and run Altair's `hvtrans` when
  HyperWorks is installed. `.frd`/`.dat` stay ASCII too.
- **Phase gate:** a milestone is done only when its automated tests pass **and** the author has signed
  off its manual checklist in `manual_verification/<milestone>/CHECKLIST.md`. Do not start the next milestone before both.
  For every milestone, write `docs/progress/<milestone>.md` (built, decisions, auto results) and a
  `manual_verification/<milestone>/` folder with `CHECKLIST.md` (hand calcs, HyperView steps) and `run.bat`.
  `run.bat` must work when started from that folder (it cds to the repo root) and write outputs to its own
  git-ignored `results\`. Update the table in `docs/progress/README.md`.
- Design and milestones: `docs/PLAN.md`; work only on the current milestone (see `docs/progress/README.md`).
  Git workflow: `docs/GIT_WORKFLOW.md`. Every change goes through a pull request that the author reviews and merges.

## Solver
CalculiX `ccx` (2.21+). Found via `CCX_PATH`, else `ccx` on `PATH`. On Windows with PrePoMax:
`CCX_PATH=C:\...\PrePoMax v3.0.0\Solver\ccx_dynamic.exe`.

Beams are CalculiX's `U1` user element (Timoshenko beam, `*BEAM SECTION,SECTION=GENERAL`). ccx rejects
`PIPE` sections on `B31`, and the expanded `B32R` pipe gives spurious reactions. U1 quirks in ccx 2.22, all pinned
in `tests/test_u1_quirks.py`:
- Displacements and section forces are right (checked against closed form and an independent stiffness solve).
- The section 1-direction must be exactly perpendicular to the beam axis (`deck_builder.orientation`).
- Printed RF is wrong, so the deck omits it and `results.reaction_sum` rebuilds reactions from section forces.
- The `S` output holds section forces (N, M2, M1, V1, V2, T*J), not stresses; `results.py` recovers von Mises.

## Commands
```
python -m venv .venv && .venv/Scripts/pip install -e .[dev]
python -m dvp_copilot.run_clause DVP-FR-01      # build, check, solve, PASS/FAIL
ruff check .
pytest            # solver tests skip when ccx is missing, unless DVP_REQUIRE_CCX=1 (CI sets it)
```
