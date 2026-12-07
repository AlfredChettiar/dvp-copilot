# CLAUDE.md

DVP Copilot: an engineer asks for a durability check in plain English; the agent finds the DVP clause, sets up the
load case through typed, tested tools, checks the model, solves it in CalculiX and reports PASS/FAIL against the clause.

## Rules
- **The LLM plans; it never writes the solver deck.** Decks come only from `deck_builder.py` and its templates,
  driven by typed `LoadCaseSpec` inputs.
- **No API key anywhere.** The LLM runs through Ollama (local) or Claude Code headless via MCP.
- **No proprietary data.** No Royal Enfield names, numbers, drawings or templates. All DVP clauses are synthetic and
  say so (`synthetic: true`); material values are handbook-typical with a cited source.
- Unit system everywhere inside the model: N, mm, tonne, s; stress in MPa. Convert at the boundary in `units.py`.
- Every solve also writes a HyperView pair: `<clause>.bdf` (Nastran model) and `<clause>.hwascii` (Altair ASCII
  results), from `hyperview.py`. HyperView does not read `.frd`. Tests check both, and run Altair's `hvtrans` when
  HyperWorks is installed. `.frd`/`.dat` stay ASCII too.
- **Phase gate (alfred's rule):** a milestone is done only when its automated tests pass **and** alfred has signed
  off its manual checklist in `verification/manual/<milestone>.md`. Do not start the next milestone before both.
  For every milestone, write `docs/progress/<milestone>.md` (built, decisions, auto results) and its manual
  checklist (hand calcs, HyperView steps), and update the table in `docs/progress/README.md`.
- Read `docs/PLAN.md` and work only on the current milestone. Git workflow: `docs/GIT_WORKFLOW.md`.

## Solver
CalculiX `ccx` (2.21+). Found via `CCX_PATH`, else `ccx` on `PATH`. On Windows with PrePoMax:
`CCX_PATH=C:\...\PrePoMax v3.0.0\Solver\ccx_dynamic.exe`.

Beams are CalculiX's `U1` user element (Timoshenko beam, `*BEAM GENERAL SECTION,SECTION=GENERAL`). ccx rejects
`PIPE` sections on `B31`, and the expanded `B32R` pipe gives spurious reactions that break the load-balance check.
U1 writes section forces (N, M1, M2, V, T) where solid elements write stresses; `results.py` recovers von Mises.

## Commands
```
python -m venv .venv && .venv/Scripts/pip install -e .[dev]
python -m dvp_copilot.run_clause DVP-FR-01      # build, check, solve, PASS/FAIL
ruff check .
pytest            # solver tests skip when ccx is missing, unless DVP_REQUIRE_CCX=1 (CI sets it)
```
