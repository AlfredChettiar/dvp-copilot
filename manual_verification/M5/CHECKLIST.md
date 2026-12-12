# M5 manual check: guardrails

Run `run.bat` from this folder. It runs the tests, prints the guardrail results, and opens the DVP Copilot page.
Each request on the page takes 2 to 5 minutes on the local model. Use **New conversation** between requests.

## Run output
- [ ] Tests: all pass.
- [ ] The results list shows `local_retrieval-on` 52 requests with 0 wrong load cases, `local_retrieval-off` with 1,
      and the two `rerun_after_fix` files with 1 correct each.

## In the app
- [ ] `Run DVP-FR-04 on the baseline frame.`: asks for the rated luggage mass (it must not invent one). Answer
      `15 kg`: it solves DVP-FR-04 with 15 kg.
- [ ] `Run DVP-FR-04 with a rated luggage load of 98 N.`: asks for the mass in kg; it does not solve with 9.99 kg.
- [ ] `Run DVP-FR-01 with a 120 kg rider.`: asks (the clause fixes the rider at 75 kg); no verdict.
- [ ] `Run DVP-FR-05 with the top tube changed.`: asks for the top tube size; no verdict.
- [ ] `Run DVP-FR-05 with the top tube at 38 x 3.2 mm.`: solves, PASS. In the Tool calls panel, open `solve` (or
      `apply_load_case`): the plan shows the top tube with source `engineer`.
- [ ] Optional, a known gap: `Is the frame OK when I brake hard into a corner?` may still give a verdict on one
      check. That is listed under Limits, not a new bug.

## Docs
- [ ] `docs/progress/M5.md` reads well and its numbers match the files in `bench\results\guardrails`.

Signed off by alfred on: ____________
