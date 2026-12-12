# M1 manual check: tools without an LLM

Run `.\run.bat` in this folder first. It runs the full test suite, every clause, the FR-04 and FR-05 variants
and the cantilever. Each run gets its own folder in `results\`, named `<clause>_<date-time>`.

## Run output
- [x] The test suite ends with "N passed" and no failures.
- [x] Verdicts: FR-01, 02, 03 and 06 PASS; FR-05 FAIL at 9.13 mm.
- [x] FR-04 without the luggage mass prints `ASK ENGINEER ... rated_luggage_mass`. With 10 kg it solves and passes.
- [x] FR-05 with a 3.2 mm top tube passes at 8.20 mm.
- [x] Every clause shows `[ok] load_balance` with an imbalance well under 0.5%.

## Hand calcs
- [x] Cantilever root stress: M = 100·500 = 50,000 Nmm; σ = M·r/I = 50000·10/4638 = **107.8 MPa**.
      The cantilever prints 107.9 MPa (the extra is the shear term).
- [x] FR-01 applied load: (75 + 75 + 60) kg × 3 g × 9.81 = **6180.3 N** down. It matches "applied" in the
      load_balance line, and the reactions are equal and opposite.
- [x] FR-06 applied load: 60 × 4 × 9.81 = **2354.4 N** down.
- [x] FR-05 load: 1 kN in +y, split as 500 N on each of the 2 HEAD nodes (check `*CLOAD` in its `.inp`).
- [x] FR-01 allowable: yield 355 MPa / 1.5 = **236.7 MPa**.

## HyperView (per clause folder in `results\`)
- [x] Open `<clause>.bdf` as the model and `<clause>.hwascii` as the results. All 191 beams show.
- [x] Contour **von Mises Stress**: the max matches the run output (FR-01 194.9 MPa on a cradle beam).
- [x] Deform with **Displacement**: the max matches (FR-01 5.87 mm). The seat rails sag for FR-01, the head moves
      in +y for FR-05, and the swing-arm pivots stay fixed in every clause.
- [x] Contour **Axial Force** and **Bending Moment** look plausible: bending peaks near the joints, not mid-tube.

## HyperMesh and OptiStruct (any clause folder in `results\`)
- [x] In HyperMesh (OptiStruct or Nastran profile), import `<clause>.bdf`. The load collector shows the FORCE
      arrows on the loaded set (FR-01: SEAT, PILLION, ENGINE_MOUNTS) and the SPC collector shows constraints on
      SWINGARM_PIVOT (DOFs 123) and HEAD (DOFs 23).
- [x] The CalculiX `<clause>.inp` will not import into HyperMesh's Abaqus reader (it drops the U1 beams). Use
      the `.bdf` instead.
- [x] Optional: run `<clause>.bdf` in OptiStruct. For FR-05 the head displacement is about 9.22 mm, 2% above
      CalculiX's 9.13 mm, because OptiStruct's PBARL tube includes shear deformation.

## Deck review
- [x] In one `<clause>.inp`, `*BOUNDARY` and `*CLOAD` match the clause YAML in `data\dvp\`.
- [x] No Royal Enfield names, numbers or drawings anywhere in `data\` or `models\`.

Signed off by alfred on: 07/12/2026