# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project uses [Semantic Versioning](https://semver.org/).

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
