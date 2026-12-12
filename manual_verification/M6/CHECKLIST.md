# M6 manual check: demo web app

Run `run.bat` from this folder. It runs the tests, then opens the new demo app in your browser at
http://localhost:8600. Use a desktop browser window at least 1280 px wide.

## Run output
- [ ] Tests: all pass.
- [ ] The browser opens on DVP Copilot: the grey baseline frame on the left, and on the right a closed
      **Example requests** panel.

## Guide and examples
- [ ] **What it can check** (top right) opens a guide: the six clauses with their pass limits (236.7 MPa is
      355 / 1.5; 284.0 is 355 / 1.25), the input DVP-FR-04 needs, the tube sizes and materials you can change, and
      what it will not do (fatigue, modal, buckling, thermal, crash; no invented loads; no other geometry).
      Close, Esc or a click outside closes it.
- [ ] Open **Example requests**: each of the five says what it shows and the request it sends. Clicking one closes
      the panel and runs it.

## Replay mode (the default; no Ollama needed; run each from Example requests)
- [ ] **Passes:** the request types itself, then the steps appear one by one with a spinner while "the model is
      planning". It ends with a green PASS card for DVP-FR-03 (229.8 MPa, 97% of the 236.7 MPa limit), and the
      frame grows into a von Mises contour with three hotspot labels. Hand check: 236.7 = 355 / 1.5.
- [ ] Click a step (for example `Building the deck and solving in CalculiX`): it opens the raw tool call and result.
- [ ] **Needs an input:** the agent asks for the rated luggage mass; click the `Answer:` button. It solves DVP-FR-04
      with 5 kg and shows PASS with two criteria (stress and displacement), opening on the displacement contour.
- [ ] **Fails:** red FAIL card, HEAD displacement y 9.134 mm against 8.5 mm (107%); the viewer opens on Displacement
      Y with the steering head in red.
- [ ] **Fix it:** the surrogate step says trust C (outside its trained range), then the solve gives PASS at
      8.199 mm. The viewer subtitle says "Modified tubes: top tube 38 x 3.2 mm" and the top tube is visibly thicker.
- [ ] **Out of scope:** a short refusal about fatigue life, no card, and the viewer goes back to the baseline frame.
- [ ] The files named in the card are in this folder's `results\`. Open the `.bdf` and `.hwascii` in HyperView: its
      von Mises peak and HEAD Y displacement match the app (same run).

## Viewer (after any solved example)
- [ ] Result list: switch between von Mises and the four displacements; the legend, its max/min element and the
      hotspot labels follow.
- [ ] Deformation scale slider, Undeformed toggle (dashed white outline), Animate (the frame breathes between
      undeformed and deformed), and Loads and supports (blue supports, white load arrows).
- [ ] Hotspots slider 0 to 10. Show above: tubes under the chosen value turn translucent grey.
- [ ] Click a tube: a box shows its element id, tube size, von Mises and the displacement of its two nodes.
- [ ] Iso, Side, Front, Top and Fit buttons; mouse drag rotates, right-drag pans, wheel zooms.

## Live mode (needs Ollama and qwen3:8b)
- [ ] Click **Live**: a line says qwen3:8b plans each step (or a red box says what to fix). Type
      `Will the frame survive hard cornering?` and send. The steps appear as the real model makes them (1 to 5
      minutes) and it ends in the same PASS card as the replay.

## Docs
- [ ] `docs/progress/M6.md` reads well.

Signed off by alfred on: __/__/____
