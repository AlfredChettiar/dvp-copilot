# Progress log

One file per milestone: what was built, the decisions taken and why, and the automated test results.
The matching manual check for each milestone is in [`manual_verification/<milestone>/`](../../manual_verification/).

**Gate:** a milestone is done only when its automated tests pass **and** alfred has ticked every box in its
manual checklist. The next milestone does not start before both.

| Milestone | Status | Auto tests | Manual check |
|---|---|---|---|
| [M0: repo and solver](M0.md) | **Done** | Pass | Signed off by alfred, 07/12/2026 |
| [M1: tools without an LLM](M1.md) | **Done** | Pass (31) | Signed off by alfred, 07/12/2026 |
| [M2: agent on a local model](M2.md) | **Done** | Pass (72 tests; live batch 10/10) | Signed off by alfred, 09/12/2026 |
| [M3: demoable MVP](M3.md) | **Done** | Pass (78) | Signed off by alfred, 12/12/2026 |
| [M4: benchmark and Claude arm](M4.md) | **Done** | Pass (91) | Signed off by alfred, 12/12/2026 |
| [M5: guardrails, surrogate tie-in and polish](M5.md) | **Done** | Pass (118) | Signed off by alfred, 13/12/2026; tagged v1.0.0 |
| [M6: demo web app](M6.md) | **Done** | Pass (138) | Signed off by alfred, 22/12/2026 |
| [M7: Claude mode in the app](M7.md) | **Waiting for manual check** | Pass (146) | |
