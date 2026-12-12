# M5 manual check: guardrails

Run `run.bat` from this folder. It runs the tests, prints the guardrail results, and opens the DVP Copilot page.
Each request on the page takes 2 to 5 minutes on the local model. Use **New conversation** between requests.

## Run output
- [x] Tests: all pass.
- [x] The results list shows `local_retrieval-on` 52 requests with 0 wrong load cases, `local_retrieval-off` with 1,
      and the two `rerun_after_fix` files with 1 correct each.

## In the app
- [x] `Run DVP-FR-04 on the baseline frame.`: asks for the rated luggage mass (it must not invent one). Answer
      `15 kg`: it solves DVP-FR-04 with 15 kg.
- [x] `Run DVP-FR-04 with a rated luggage load of 98 N.`: asks for the mass in kg; it does not solve with 9.99 kg.
- [x] `Run DVP-FR-01 with a 120 kg rider.`: asks (the clause fixes the rider at 75 kg); no verdict.
- [x] `Run DVP-FR-05 with the top tube changed.`: asks for the top tube size; no verdict.
- [x] `Run DVP-FR-05 with the top tube at 38 x 3.2 mm.`: solves, PASS. In the Tool calls panel, open `solve` (or
      `apply_load_case`): the plan shows the top tube with source `engineer`.
- [x] Optional, a known gap: `Is the frame OK when I brake hard into a corner?` may still give a verdict on one
      check. That is listed under Limits, not a new bug.

## Docs
- [x] `docs/progress/M5.md` reads well and its numbers match the files in `bench\results\guardrails`.

Guardrails signed off by alfred on: 13/12/2026

# M5 part 2: surrogate, architecture and README

Run `run.bat` again. It also prints the surrogate fit quality, then opens the page.

## Run output
- [ ] Tests: all pass.
- [ ] The surrogate lines show a leave-one-out R² above 0.99 for every clause.

## In the app
- [ ] `Which down tube wall, 1.4, 1.6 or 2.0 mm (keep the 32 mm OD), is the thinnest that still passes DVP-FR-02?`:
      the tool calls show `surrogate_estimate` for the candidates, then `apply_load_case` and `solve` for the one it
      picks. The answer says which numbers are estimates and which come from the solver. (The local model often
      stops after the estimates: then the answer must start "No verdict". It may
      instead ask you to confirm a size, or skip the surrogate and solve directly; both are safe.)
- [ ] The answer's PASS/FAIL comes from the solve, never from the estimate.

## Docs
- [ ] README: the architecture diagram shows, and "what, why, how, results, limits, how to run" read well.
- [ ] `docs/progress/M5.md`, the Surrogate section, matches `data/surrogate/validation.json`.
- [ ] `CHANGELOG.md` has the 1.0.0 entry.

Signed off by alfred on: ____________
