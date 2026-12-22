# Manual verification

Hand checks alfred runs and signs off, kept apart from the automated tests in `tests/`. One folder per milestone:

| Milestone | Folder | What to do |
|---|---|---|
| M0 | [M0/](M0/) | Run `run.bat`, then work through `CHECKLIST.md` |
| M1 | [M1/](M1/) | Run `run.bat`, then work through `CHECKLIST.md` |
| M2 | [M2/](M2/) | Run `run.bat`, then work through `CHECKLIST.md` |
| M3 | [M3/](M3/) | Run `run.bat` (it opens the demo page), then work through `CHECKLIST.md` |
| M4 | [M4/](M4/) | Run `run.bat` (tests, results table, three reruns per arm), then work through `CHECKLIST.md` |
| M5 | [M5/](M5/) | Run `run.bat` (tests, guardrail results, opens the app), then work through `CHECKLIST.md` |
| M6 | [M6/](M6/) | Run `run.bat` (tests, opens the new demo app in the browser), then work through `CHECKLIST.md` |
| M7 | [M7/](M7/) | Run `run.bat` (tests, opens the app; needs Claude Code logged in), then work through `CHECKLIST.md` |

How it works:
- Open PowerShell **in the milestone folder** (in Explorer: right-click the folder, Open in Terminal) and run `.\run.bat`.
  It runs everything for that milestone from the repo root, so paths always work.
- Outputs (decks, `.frd`, `.bdf`, `.hwascii`) land in that milestone's `results\` folder. That folder is
  git-ignored, so rerun freely.
- Tick each box in `CHECKLIST.md` (`- [ ]` → `- [x]`) and fill in the sign-off line.

**Gate:** a milestone is done only when its automated tests pass and every box in its checklist is ticked.
The next milestone does not start before both.
