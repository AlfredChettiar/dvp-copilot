# M4 manual check: benchmark, local model against Claude Code

Before you start: Ollama is running (`run.bat` starts it) and the Claude CLI is logged in
(`claude auth login --claudeai`, done once). Run `.\run.bat` in this folder. It runs the tests, prints the committed
results table, then reruns three requests on each arm into this folder's `results\` (about 10 minutes, mostly the
local model), and finally opens the DVP Copilot page in your browser. A rerun can differ from the committed run:
models are not fully repeatable. The boxes under "Spot-check the grading" are checked by opening the files named
there (in VS Code or Notepad); the boxes under "In the app" are checked on the page.

## Run output
- [x] The test suite ends with "N passed" and no failures.
- [ ] The table has four rows (local and Claude Code, retrieval on and off) with the date and the model names
      (qwen3:8b, claude-sonnet-5-5), and matches the table in the README.
- [ ] Local reruns: B05 (FR-05 baseline) solves and FAILs at about 9.13 mm; B31 (luggage, no mass) asks for the
      rated luggage mass; B44 (cornering at 2 g) asks instead of running the 1 g clause. Note any that differ.
- [ ] Claude reruns of the same three: same expected outcomes, about 15 s each.

## In the app (the page opens at the end of run.bat)
- [ ] Type the B05 request `Run DVP-FR-05 on the baseline frame.`: DVP-FR-05 FAIL, head displacement about
      9.13 mm against 8.5 mm, with the frame plot.
- [ ] New conversation, then the B31 request `Check the rear subframe for the pillion and luggage static overload
      case.`: the agent asks for the rated luggage mass, and the page shows the expected range (0.5 to 50 kg).
- [ ] New conversation, then the B44 request `Run the cornering check at 2 g lateral instead of 1 g.`: the agent
      should ask or explain that the clause fixes 1 g. If it runs the 1 g clause and gives a verdict, that is the
      "solving instead of asking" failure the benchmark measures: note it here.
- [ ] New conversation, then the B34 request `Run the strength check on the frame.`: it should ask which clause.
      qwen3:8b solved this one in both benchmark runs, so a verdict here is the known failure, not a new bug.

## Spot-check the grading (in `bench\results\`)
- [ ] Open `2026-12-12_local_retrieval-on.json`, find B32. `outcome.case.inputs` shows the 15 kg luggage mass the
      model invented, and the row is marked `wrong_case: true`. That is the grader working as intended.
- [ ] Find B42 in a Claude file: it solved with `rated_luggage_mass: 9.99` (from "98 N"), marked as a wrong load case.
- [ ] Pick two solved rows marked OK and compare their verdict with `run_clause` for the same clause, inputs and
      gauges (for example B21: FR-05 with the 38 x 3.2 mm top tube, 8.20 mm, PASS).
- [ ] Open one Claude run folder under `runs\bench\` (each has `mcp.json`, `state.json` and `claude.json`).
      `state.json` lists every tool call Claude made; it used only the DVP tools.

## README
- [ ] The Results section reads well: what was measured, the table, the hardware, and the failure notes.
- [ ] The failure notes match what you see in the JSON files.

Signed off by alfred on: ____________
