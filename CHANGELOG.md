# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- **M7 Claude mode** in the demo web app: Claude Code plans the check on the user's own login (no API key), with the
  same tools, guardrails, live steps and results summary as Live mode. `DVP_CLAUDE_MODEL` picks the model.

### Fixed
- After an update, the browser could keep showing the old demo app page. It now checks for a newer one on every load.

## [1.1.0] - 2026-12-22

### Added
- **M6 demo web app** (`python -m dvp_copilot.web`): a 3D results viewer (banded von Mises and displacement
  contours, deformed shape and animation, hotspots, threshold, probe, loads and supports) next to a chat that shows
  each agent step live and ends with a results summary built from the tool results. Replay mode for recordings.
- `python -m dvp_copilot.export_demo <site>/demo`: a static copy of the demo web app that plays the five examples from
  a recording, for the portfolio. The app now also fits phone screens.

### Fixed
- Masses written as "120 kilo", "0.12 tonne" or "120-kg" are now read by the guardrails. Before, a rider mass that
  conflicts with the clause went through unnoticed in those forms, and "11-lb" was read as 11 kg.

## [1.0.0] - 2026-12-13

### Added
- **M4 benchmark:** 52 synthetic requests in five kinds, graded in code against solved expected load cases; a Claude
  Code arm that drives the same tools through an MCP server (no API key); results tables in the README.
- **M5 guardrails:** `apply_load_case` checks the plan against the engineer's words before staging it (clause
  grounded in the request, inputs only from masses the engineer gave, no conflicting stated loads, requested changes
  present) and records the source of every value. Wrong load cases on the benchmark: local model 11 to 1 over 104
  requests (that one since fixed), Claude 2 to 0. 12 held-out requests (`bench/requests_holdout.yaml`).
- **Surrogate:** `surrogate_estimate`, a Gaussian process per clause over the tube wall thicknesses, fitted on 360
  CalculiX solves (`dvp-copilot surrogate-sample`, `surrogate-r2`); bands calibrated on separate solves; screening
  only, never a verdict.
- Architecture diagram (`docs/img/architecture.svg`).

### Fixed
- The Claude child process no longer inherits the host session's token; replies are saved as UTF-8.
- Guardrail false block when the model restates the clause's own material; a requested tube change is no longer met
  by the current size.
- A final answer with PASS or FAIL but no solve in the request is sent back once, then marked "No verdict".

## [0.1.0] - 2026-12-12

### Added
- **M2 agent:** a local LLM (Ollama, `qwen3:8b`) plans with typed tools: `search_dvp` (BM25), `get_clause`,
  `load_model`, `apply_load_case`, `run_checks`, `solve`, `ask_engineer`. It is capped at 12 tool calls, stops to
  ask the engineer for missing inputs, and refuses fatigue, modal, buckling, thermal and crash questions in code.
- Engineer inputs are parsed and range-checked in code ("5", "5 kg", "the rated luggage mass is 5 kg").
- A 10-request benchmark (`bench/m2_requests.yaml`) with a grader; the last batch scored 10/10.
- **M3 demo page** (`app/streamlit_app.py`): chat, a live tool-call trace, a PASS/FAIL table per criterion and a
  von Mises plot on the deformed frame. It checks Ollama on load and says what to do if Ollama is not running.
- `find_ccx` finds a PrePoMax CalculiX install on its own.
- An edited demo video (`docs/img/demo.mp4`) and the scripts that make it (`tools/demo`).

## M1 - 2026-12-07 (untagged)

### Added
- Tools without an LLM: six synthetic DVP clauses, a beam frame model, five pre-solve checks, a CalculiX deck
  writer and solver runner, and `.bdf` and `.hwascii` output for HyperMesh and HyperView.
