# M7 manual check: Claude mode

Run `run.bat` from this folder. It checks the Claude Code login, runs the tests, then opens the app at
http://localhost:8600. Each request uses a little of your Claude plan.

## Run output
- [ ] The login check says `"loggedIn": true`. Tests: all pass.

## Claude mode
- [ ] Click **Claude**: a line says Claude Code (sonnet) plans each step, uses your login and plan, and that your
      messages and the tool results go to Anthropic.
- [ ] Send `Will the frame survive hard cornering?`. Steps appear one by one while "Claude is planning the next step".
      It ends in a green PASS card for DVP-FR-03: 229.8 MPa against 236.7 MPa (355 / 1.5), the same as Replay mode.
      The end of the card names the Claude model that planned it.
- [ ] **New conversation**, then `Check the rear subframe for the pillion and luggage overload case`. Claude asks for the
      rated luggage mass and the reply gives the range, 0.5 to 50 kg.
- [ ] Answer `900 kg`: "Not accepted", at once and without a Claude step. Then answer `5 kg`: PASS, 93.8 MPa and
      3.081 mm, with rated_luggage_mass = 5 kg in the load case step.
- [ ] **New conversation**, then
      `Run the steering head lateral stiffness check with the top tube at 38 mm OD x 3.2 mm wall`: PASS at 8.199 mm
      against 8.5 mm, and the thicker top tube shows in the viewer.
- [ ] `What is the fatigue life?`: refused at once, no steps.
- [ ] Open the `.bdf` and `.hwascii` from one Claude run in HyperView (this folder's `results\claude_...`): the von Mises
      peak matches the card.

## The other modes still work
- [ ] **Replay**: play one example request.
- [ ] **Live** (needs Ollama and qwen3:8b): the cornering request ends in the same PASS card.

## Docs
- [ ] `docs/progress/M7.md` reads well.

Signed off by alfred on: __/__/____
