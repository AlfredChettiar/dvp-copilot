# M0 manual check: solver works

Run `.\run.bat` in this folder first. It runs the cantilever tests and writes `results\cantilever\`.

- [x] Both cantilever tests show PASSED in the run.bat output.
- [x] Hand calc. Steel tube OD 20 x 2 mm, L = 500 mm, P = 100 N, E = 210000 MPa.
      I = π/64 (20⁴ − 16⁴) = 4638 mm⁴. Tip deflection PL³/3EI = 100·500³/(3·210000·4638) = **4.279 mm**.
      The run.bat output prints the solver's tip deflection beside this value.
- [x] In HyperView, open `results\cantilever\CANTILEVER.bdf` as the model and `CANTILEVER.hwascii` as the
      results. The tip displacement magnitude is 4.279 mm and the root node does not move.
- [x] Open `results\cantilever\CANTILEVER.inp` in a text editor. `*BOUNDARY` fixes node set ROOT in DOFs 1 to 6,
      and `*CLOAD` puts −100 N in DOF 2 at node 11.

Signed off by alfred on: ____________
