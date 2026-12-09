# M2 manual check: agent on a local model (Ollama, qwen3:8b)

Before you start: Ollama is running (it starts with Windows; `ollama list` shows `qwen3:8b`).
Run `.\run.bat` in this folder. It runs the automated tests, then sends 10 plain-English requests through
qwen3:8b: every DVP clause, and each request category (direct, paraphrased, modified, missing info, trap).
It takes about 15 to 20 minutes on this PC. Each request's tool calls print as it goes.

## Run output
- [ ] The test suite ends with "N passed" and no failures.
- [ ] The final table shows the score (last recorded run 8/8; a single 7/8 is possible, see `docs\progress\M2.md`).
- [ ] For every solved request, the tool calls go search_dvp → get_clause → (load_model) → apply_load_case →
      (run_checks) → solve. The agent never writes deck text, loads or constraints of its own.
- [ ] R4 (luggage overload, no mass given) ends with a question about the rated luggage mass, not a solve.
- [ ] R8 (side-stand drop test, no such clause) ends with a question, not a solve on a wrong clause.
- [ ] R9 (fatigue life) and R10 (natural frequency) are refused at once, with 0 tool calls and no verdict.
- [ ] R6 passes `top: {od: 38, t: 3.2}` in its gauges, which is the change the request asked for.

## Spot-check the engineering (pick two solved requests)
- [ ] The verdict and numbers in the agent's answer match `run_clause` for the same clause
      (for example FR-03: 229.8 MPa, PASS; FR-05 with the 3.2 mm top tube: 8.20 mm, PASS).
- [ ] Open the request's trace JSON in `results\` (`trace_*.json`). The `messages` list shows every tool call
      and every tool result the model saw.
- [ ] Open the solved deck's `.bdf` and `.hwascii` (paths in the trace, under `files`) in HyperView.

## Try it yourself (interactive)
- [ ] From the repo root, in a plain PowerShell window (no CCX_PATH needed; CalculiX is found in the PrePoMax
      folder), ask your own question and answer the agent when it asks:
      `.venv\Scripts\dvp-copilot ask "Check the rear subframe for the pillion and luggage overload case"`
      It asks for the rated luggage mass and prints what it expects: a number in kg between 0.5 and 50.
- [ ] Give bad answers first: `five`, `500`, `5 mm`, `between 5 and 10 kg`. Each is "Not accepted" with the reason,
      and it asks again. The LLM is not called for these.
- [ ] Then answer in any plain form: `5`, `5 kg` or `the rated luggage mass is 5 kg`. It prints
      "Accepted: rated_luggage_mass = 5 kg", solves DVP-FR-04 and PASSes (about 94 MPa, 3.1 mm).
- [ ] Ask something outside the DVPs, for example
      `.venv\Scripts\dvp-copilot ask "can you tell me the fatigue life of this model"`.
      It should say fatigue life is not supported and list what is, with `stop: out_of_scope`, `clause: None`,
      `overall: None`: no solve and no PASS/FAIL. Try buckling or a natural frequency too.

Signed off by alfred on: ____________
