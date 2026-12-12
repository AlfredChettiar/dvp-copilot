# M3 manual check: the demo page

Before you start: `run.bat` starts Ollama if it is not running, and warns if `qwen3:8b` is not installed. If the
page shows a red box at the top, it says what to do (start Ollama, or `ollama pull qwen3:8b`). Run `.\run.bat` in this folder. It runs the automated tests,
then starts the page at http://localhost:8501 (it opens in your browser; Ctrl+C in the terminal stops it).
Each request takes about 0.5 to 3 minutes on this PC, and longer as one conversation grows, so press
**New conversation** between the scenarios below.

## Tests
- [x] The test suite ends with "N passed" and no failures.

## The page
- [x] With Ollama closed (quit it from the tray), reload the page: a red box says Ollama is not running and how
      to start it. Start Ollama, reload: the box is gone.
- [x] Three columns: Chat, Tool calls and Result; the sidebar has the model name, the retrieval switch,
      New conversation and five example buttons.
- [x] While the agent works, the Tool calls column shows each call as it happens.

## Scenario 1: passes
- [x] Press **Passes** ("Will the frame survive hard cornering?"). The answer names DVP-FR-03 and PASS,
      about 229.8 MPa against 236.7 MPa.
- [x] Tool calls: search_dvp, get_clause, (load_model), apply_load_case, (run_checks), solve. Open one: it shows
      the arguments and the result.
- [x] Result: the PASS/FAIL table, and the frame plot coloured by von Mises on the deformed shape (dashed lines are
      the undeformed frame). The black dot marks the highest stress, in the seat rail, as the summary line above the table says.

## Scenario 2: needs an input
- [x] New conversation, then **Needs an input**. The agent asks for the rated luggage mass, and the page adds what
      it expects: a number in kg between 0.5 and 50.
- [x] Type `five`: "Not accepted", with the reason, straight away (no agent run).
- [x] Type `the rated luggage mass is 5 kg`: DVP-FR-04 PASS (about 94 MPa, 3.1 mm).

## Scenario 3: fails, then the fix passes
- [x] New conversation, then **Fails**. DVP-FR-05 FAIL: head displacement about 9.13 mm against 8.5 mm.
- [x] Then **Fix it** (top tube 38 mm x 3.2 mm). DVP-FR-05 PASS, about 8.20 mm. The Solve dropdown in the Result
      column now lists both solves; switch between them and compare the plots.

## Scenario 4: out of scope
- [x] Press **Out of scope** (fatigue life). An immediate refusal, no tool calls, no verdict.

## Files
- [x] In the Result column, open **Files**. The `.bdf` and `.hwascii` of a solve are in this folder's `results\`
      and open in HyperView.

## README and recording
- [x] The README reads well, and its run steps match what you did.
- [ ] Record a 60 to 90 second screen recording of scenarios 2 and 3 (Win+Alt+R with the Xbox Game Bar, or the
      Snipping Tool), speeding up the waits. Save it as `docs/img/demo.mp4` (or a GIF) and tell me; I will link it
      from the README before the `v0.1.0` tag.

Signed off by alfred on: ____________
